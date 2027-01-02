extends Node3D
# 주인공을 띄워서 걷고 뛰게 하는 가로 화면 게임. (만드는 방법과 수치는 Claude가 정한 결정이다. game/README.md)

const LABEL := {"idle": "서 있기", "walk": "걷기", "run": "뛰기"}
# 자동 화질: GPU 시간이 한 장의 시간의 이만큼보다 짧으면 해상도를 올린다 (30장에서 21 ms, 40장에서 16 ms). 한 단계(5%)를 올리면 GPU 시간이 많아야
# 21% 늘므로, 올린 뒤에도 내리는 기준(0.84)에 닿지 않는다. 0.54였을 때에는 S24+가 30장에서 GPU 19 ms를 쓰며 55%에 머물렀다 (0.1.194)
const AUTO_LOW := 0.64
const AUTO_HIGH := 0.84 # 이보다 길면 내린다 (30장에서 28 ms, 40장에서 21 ms)
# 자동 화질은 해상도를 바꿀 때마다 물결과 먼 숲의 잔무늬가 한 번에 바뀌어 화면이 떨린다(#27). 그래서 드물게만 바꾼다.
# (Claude가 정한 결정)
# "시원하게"(처음 값, 사용자가 정함 2027-01-02: 폰이 뜨거워서 해상도의 기준을 낮추었다): 한 장의 시간의 54%보다 길면 내리고, 40%보다 짧을 때만 올린다
# (30장에서 18 ms와 13 ms). S24+는 위의 기준에서 65%까지 올라가 한 장에 26 ms를 썼다 (0.1.259). 위의 기준은 설정의 "선명하게"다
const COOL_LOW := 0.40
const COOL_HIGH := 0.54
var auto_cool := true
const AUTO_START := 0.5 # 처음 켤 때의 배율. 예전에는 1.0에서 시작해 켜자마자 10초 동안 매초 해상도를 낮췄다.
const AUTO_DOWN_S := 2 # 이만큼 잇달아 무거우면 낮춘다(초)
const AUTO_UP_S := 6 # 이만큼 잇달아 가벼우면 올린다(초). 올리는 것은 주인공이 움직일 때만 한다.
const AUTO_HOLD_S := 15.0 # 한 번 바꾼 뒤에는 이만큼 바꾸지 않는다(초)
const RESULT_FONT := 26 # 결과 창의 글자 크기. 글이 길면 show_result가 줄인다
const SETTINGS_PATH := "user://settings.cfg"
# 한 초에 그리는 장수의 제한(pace.gd). Godot 4.8은 안드로이드에서 화면 버퍼를 다시 만들 때(켤 때, 다른 앱에서 돌아올 때) 이 제한을
# 프레임 간격 조정기(Swappy)에 다시 알리지 않는다. 그러면 120 Hz 화면에서 프레임이 25, 33, 42 ms 간격으로 들쑥날쑥
# 나가서, 게임 안의 시계로는 고른 30 fps인데도 화면이 떨린다. 그래서 1초마다 다시 알린다(#27, Claude가 정한 결정).
var pace_fps := 30 # 지금의 장수. 시험(testrun.gd)은 0으로 두고 프레임을 하나씩 넘긴다
var pace_pick := 30 # 사용자가 고른 장수. 화면이 고르게 낼 수 없으면 pace_fps만 30으로 낮춘다
# 자리마다의 장수 (#26, Claude가 정한 결정): 원해는 집의 것을 모두 숨겨 GPU 시간이 집의 3분의 2라서 60장까지 올린다. S24+의 0.1.196은 원해에서
# 60장을 청하자 60장이 고르게 나갔고(고르지 않은 몫 0%), 집에서는 19~23 ms가 들어 60장(16.7 ms)이 될 수 없었다. 버튼에서 30을 고르면 어디서나 30장이다
const PACE_SEA := 60
const SEA_SCALE := 0.55 # 원해의 60장에서 처음 쓸 해상도: S24+가 57%에서 13 ms였다. 60장의 내리는 기준은 14 ms다
var pace_ok := {"home": 0, "sea": 0} # 버티지 못해 낮춘 뒤 자리 잡은 장수. 0이면 낮춘 적이 없다
var pace_cap := 0.0 # 40장을 고르게 낼 수 없었던 화면의 주사율. 설정에 남겨서 다음에 켤 때 처음부터 30장으로 시작한다. 0이면 모른다
var pace_try := -1 # 화면이 이제 더 올라가는지 조용히 다시 묻는 차례(초). 0보다 작으면 묻지 않는다
var pace_ask := {} # 화면에 주사율을 청한 기록: 횟수, 청하기 전의 두 값, 청하지 못한 까닭. 재기가 적는다
var pace_note := "" # 버튼에 덧붙이는 글
var pace_why := "" # 낮춘 까닭. "재기"의 결과에 적는다
var pace_bad := 0 # 고르게 내지 못한 시간(초)
var screen_hz := 0.0
var clock := Pace.new()
const PHOTO_ALBUM := "HeroWalk" # 사진을 모으는 앨범(Pictures/HeroWalk)
const FSR_SHARPNESS := 1.0 # FSR 선명화의 세기: 0이 가장 날카롭고 2가 가장 무르다 (Godot의 기본은 0.2)

var world: World
var hero: Hero
var camera: Camera3D
var input: PlayerInput
var cam_far := 9.0 # 카메라가 물러나는 가장 먼 거리 (m)
var cam := {"yaw": 0.55, "pitch": 0.14, "dist": 4.2, "target": Vector3(0, 1.1, 0)}
var paused := false # 시험에서 한 프레임씩 넘길 때 멈춘다
var cam_clear := 1.0 # 카메라가 집에 막혀 당겨진 비율 (1이면 막히지 않음)
var cam_ground := 1.0 # 카메라가 땅에 막혀 당겨진 비율
var indoor_k := 0.0 # 카메라가 집 안에 있는 정도(0~1). 집 안에서는 노출을 올린다(눈이 어둠에 익는 것처럼).
const EXPOSURE_IN := 1.7
const EXPOSURE_NIGHT_IN := 2.3 # 밤의 집 안: 창과 문의 빛이 없으므로 화덕의 빛에 눈이 익은 만큼 더 올린다 (#37)
# 집 안의 채도와 대비. 바깥의 값을 바꿔도(#29) 사용자가 좋다고 한 집 안의 색이 바뀌지 않게 따로 둔다.
const SATURATION_IN := 1.05
const CONTRAST_IN := 1.04
var hero_in_k := 0.0 # 주인공이 집 안에 있는 정도(0~1)
const INDOOR_DIST := 3.2 # 집 안에서 카메라의 거리의 상한(m)
var use_focus := {} # 가구를 쓰는 동안 카메라가 보는 자리 (FurnitureUse.spots의 하나)
const LIE_PITCH := 0.62 # 누웠을 때 카메라가 내려다보는 가장 작은 각(rad)
const INDOOR_PITCH := 0.14 # 집 안에서 더하는 카메라의 내려다보는 각(rad)
# 올려다보기 (Claude가 정한 결정): 손가락을 아래로 끌면 카메라가 땅 가까이 내려가며 하늘과 산꼭대기를 올려다본다.
# 카메라의 자리는 PITCH_ORBIT_MIN까지만 내려가고, 그보다 더 올려다보면 자리는 두고 고개만 든다.
# 땅에 닿으면 카메라를 위로 밀지 않고 주인공 쪽으로 당긴다. 위로 밀면 다시 내려다보게 되기 때문이다.
const PITCH_MIN := -0.78
const PITCH_ORBIT_MIN := -0.30
const CAM_GROUND := 0.35 # 카메라와 땅 사이를 띄우는 높이(m)

# 화면 위의 글과 버튼
var status_label: Label
var shutter: Shutter # 사진을 찍는 효과
var tips: TipsUI # 조작 안내 (#101)
var btn_outfit: Button
var btn_model: Button
var btn_quality: Button
var btn_smooth: Button
var btn_swap: Button
var btn_mood: Button
var btn_season: Button
var btn_time: Button
var btn_sound: Button
var btn_bench: Button
var btn_photo: Button
var ui_layer: CanvasLayer
var ui_root: Control
var debug_top: Control # 화면 위의 상태 글자와 흰 버튼들. 만드는 동안에만 쓰는 것이라 "디버그" 버튼으로 펴고 접는다
var btn_debug: Button # 일시정지 화면에 있다 (pause_ui.gd)
var pause_ui: PauseUI
var cal: Calendar # 날짜와 세월 (#103)
var dates: DateUI
var debug_on := false
var minimap: Minimap # 미니맵 (#91)
var settings_ui: SettingsUI
var title: TitleUI # 메인 화면 (#100). 시험에서는 띄우지 않는다
var sheet: MapSheet # 확대 지도 (#93)
var walker := Walker.new() # 지도에서 고른 곳까지 스스로 걸어가기 (#93)
var toast: Label
var boot_note: Label
var result_panel: PanelContainer
var result_label: Label
var result_buttons: HBoxContainer
var bench: Bench
var interact: Interact # 가까이 있는 사람이나 물건 고르기 (#66)
var cam_look := 0.0 # 이번 프레임에 손가락으로 화면을 돌린 크기
var ride: BoatRide # 배에 앉아 물 위를 미끄러지는 시험 (#59)
var sea: Sea # 원해 (sea.gd, #75)
var use: FurnitureUse # 가구 쓰기: 앉기, 눕기, 전리품 보기 (#47)
var talk: Talk # 사람에게 집중하기: 마주 서기와 어깨 너머의 카메라 (#67, #69)
var act_ui: InteractUI # 할 일의 이름과 버튼 (#67)
var dark_rect: ColorRect

# 자동 화질
var render_scale := 1.0
var auto_heavy := 0 # 자동 화질: 잇달아 무거웠던 초
var auto_light := 0 # 잇달아 가벼웠던 초
var auto_hold := 0.0 # 해상도를 바꾼 뒤 지난 시간(초)
var auto_ceiling := 1.0 # 이번에 켠 동안 무거웠던 배율 바로 아래. 이보다 위로는 다시 올리지 않아서 오르내림을 되풀이하지 않는다.
var gpu_ms := 0.0
var gpu_acc := 0.0
var gpu_n := 0
var auto_t := 0.0
var hud_t := 0.0

func _ready() -> void:
	RenderingServer.viewport_set_measure_render_time(get_viewport().get_viewport_rid(), true)
	# 시험은 한 번에 만든다. 켤 때는 로딩 화면을 띄우고, 사이사이 화면을 그리며 만든다 (#100)
	var boot: BootUI = null
	if not testing() or "--test=boot" in OS.get_cmdline_user_args():
		# 여기서 장수를 60으로 올리지 않는다. 화면에 60 Hz를 청하게 되어, 40장을 고르게 내지 못하고 6초 뒤에 30장으로 내려갔다 (0.1.219~0.1.221)
		Spinner.loading = true
		Spinner.show_ring() # 켜자마자 띄우지 못했으면 한 번 더 해 본다
		boot = BootUI.new()
		add_child(boot)
		await get_tree().process_frame
	Spinner.mark("스크립트")
	world = World.new()
	add_child(world)
	if boot != null:
		world.visible = false # 만드는 동안 물에 비친 그림이 덜 된 농장을 그리지 않는다
		world.process_mode = Node.PROCESS_MODE_DISABLED
		# 고리를 안드로이드가 돌리면 자주 그릴 까닭이 없다. 화면을 기다리는 시간이 줄어 더 빨리 켜진다
		world.slice = BUILD_MS if not Spinner.on else 100
	world.planting = "--test=plant" in OS.get_cmdline_user_args()
	await world.build()
	Spinner.mark("농장")
	world.gust_rng.randomize() # 바람이 부는 때는 켤 때마다 다르다. 시험에서는 testrun.gd가 씨앗을 고정한다
	hero = Hero.new()
	hero.world = world
	add_child(hero)
	await world.breathe()
	hero.use_rig("outfit", "full")
	Spinner.mark("주인공")
	await world.breathe()
	Spinner.mark("그리기1")
	# 처음 자리: 마당에 서서 선착장과 건너편 벽의 폭포 쪽을 본다 (pipeline/terrain/bake.py가 정한다)
	var st: Dictionary = world.terrain.start
	hero.place(st.pos[0], st.pos[1], st.hero_yaw)
	cam.yaw = st.cam_yaw
	interact = Interact.new()
	interact.setup(self)
	use = FurnitureUse.new()
	use.setup(self)
	ride = BoatRide.new()
	ride.setup(self)
	sea = Sea.new()
	sea.visible = false
	add_child(sea)
	sea.setup(self)
	talk = Talk.new()
	talk.setup(self)
	camera = Camera3D.new()
	camera.fov = 48
	camera.near = 0.1
	camera.far = 2500
	camera.cull_mask = 0xFFFFF & ~world.REFLECT_LAYER # 물에 비친 그림만 그리는 판은 반사 카메라만 본다
	add_child(camera)
	Spinner.mark("배와 도구")
	if boot != null: await get_tree().process_frame
	Spinner.mark("그리기2")
	_build_ui()
	await world.breathe()
	Spinner.mark("버튼")
	var vc := ConfigFile.new()
	vc.load(SETTINGS_PATH)
	var pick := int(vc.get_value("view", PACE_KEY, Pace.ORDER[0]))
	pace_cap = float(vc.get_value("view", "cap", 0.0))
	auto_cool = bool(vc.get_value("view", "cool", true))
	_set_smooth(pick if pick in Pace.ORDER else Pace.ORDER[0], false)
	if pace_fps == 30 and pace_pick == 40: pace_try = 0
	screen_hz = Pace.screen()
	_reapply_pace()
	_apply_quality()
	Spinner.mark("화질")
	_update_camera(0.0, true)
	_start_sound()
	Spinner.mark("소리")
	world.slice = 0
	world._held.clear()
	world.visible = true
	world.process_mode = Node.PROCESS_MODE_INHERIT
	booted = true
	Spinner.loading = false
	if not (testing() and boot == null): open_title()
	if boot != null: title.boot = boot
	Spinner.mark("장면")
	# 시험 (game/tests/): 명령줄에 --test=... 가 있을 때만 붙는다
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--device-test="):
			var dt = load("res://scripts/devicetest.gd").new()
			dt.main = self
			add_child(dt)
			break
		if a.begins_with("--test="):
			var tr = load("res://scripts/testrun.gd").new()
			tr.main = self
			add_child(tr)
			break

const BUILD_MS := 14 # 켤 때 한 장에 농장을 만드는 시간(ms). 로딩 아이콘이 고르게 돌 만큼 짧고, 켜는 시간을 많이 늘리지 않을 만큼 길다
var booted := false # 다 만들었다

# 시험으로 켰는가. 시험은 메인 화면을 거치지 않고 바로 마당에서 시작한다
func testing() -> bool:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--test=") or a.begins_with("--device-test="): return true
	return false

func open_title(which := -1) -> void:
	if title == null:
		title = TitleUI.new()
		ui_root.add_child(title)
		ui_root.move_child(title, settings_ui.get_index()) # 설정 창은 메인 화면 위에 뜬다
		title.setup(self, which)
	else: title._open(which)

func at_title() -> bool:
	return title != null and title.on

func _build_ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	ui_layer = layer
	var root := Control.new()
	ui_root = root
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.theme = Look.theme()
	layer.add_child(root)
	# 잠들 때 화면을 덮는 검정. 버튼의 아래에 둔다
	dark_rect = ColorRect.new()
	dark_rect.color = Color(0, 0, 0, 0)
	dark_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	dark_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	dark_rect.visible = false
	root.add_child(dark_rect)
	input = PlayerInput.new()
	root.add_child(input)

	var top := MarginContainer.new()
	top.set_anchors_preset(Control.PRESET_TOP_WIDE)
	top.mouse_filter = Control.MOUSE_FILTER_IGNORE
	for side in ["left", "right", "top"]:
		top.add_theme_constant_override("margin_" + side, 18)
	top.add_theme_constant_override("margin_right", int(PauseUI.WIDE) + 10) # 오른쪽 끝은 사진과 일시정지 버튼의 자리
	root.add_child(top)
	debug_top = top
	var col := VBoxContainer.new()
	col.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_theme_constant_override("separation", 10)
	top.add_child(col)
	var row := HBoxContainer.new()
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(row)
	var status := PanelContainer.new()
	status.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(status)
	status_label = Label.new()
	status_label.text = LABEL.idle
	status.add_child(status_label)
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	spacer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(spacer)
	btn_outfit = _button(row, "옷: 입음", _on_outfit)
	btn_model = _button(row, "모델: 원본", _on_model)
	btn_quality = _button(row, "", _on_quality)
	btn_mood = _button(row, "", _on_mood)
	_mood_label()
	# 둘째 줄: 사진(조작 버튼을 뺀 화면을 폰의 사진 폴더에 저장)과 재기(정해 둔 길을 30초 돌며 fps를 잰다) (#26)
	var row2 := HBoxContainer.new()
	row2.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(row2)
	var spacer2 := Control.new()
	spacer2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	spacer2.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row2.add_child(spacer2)
	btn_swap = _button(row2, "조작 좌우 바꾸기", func(): set_swap(not input.swapped))
	btn_smooth = _button(row2, "", _on_smooth)
	btn_season = _button(row2, "", _on_season)
	btn_time = _button(row2, "", _on_time)
	_season_label()
	_time_label()
	btn_sound = _button(row2, "", _on_sound)
	btn_photo = _button(row2, "사진", func(): take_photo(false))
	btn_bench = _button(row2, "재기 (1분)", start_bench)
	input.blockers = [btn_outfit, btn_model, btn_quality, btn_smooth, btn_mood, btn_swap, btn_season, btn_time, btn_sound, btn_photo, btn_bench]
	var dc := ConfigFile.new()
	dc.load(SETTINGS_PATH)
	set_debug(bool(dc.get_value("view", "debug", false)))
	input.set_swapped(bool(dc.get_value("view", "swapped", false)))

	# 사람이나 물건 가까이에서만 뜨는 버튼. 화면을 돌리는 엄지손가락 가까이에 둔다
	act_ui = ActLook.new()
	root.add_child(act_ui)
	act_ui.setup(input)
	act_ui.chosen.connect(_press)
	minimap = Minimap.new()
	root.add_child(minimap)
	minimap.setup(self)
	sheet = MapSheet.new()
	root.add_child(sheet)
	sheet.setup(self)
	settings_ui = SettingsUI.new()
	root.add_child(settings_ui)
	root.move_child(sheet, settings_ui.get_index()) # 지도가 위의 버튼들을 덮는다
	settings_ui.setup(self)
	pause_ui = PauseUI.new()
	root.add_child(pause_ui)
	pause_ui.setup(self)
	walker.setup(self)

	toast = Label.new()
	toast.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	toast.grow_horizontal = Control.GROW_DIRECTION_BOTH
	toast.position.y -= 110
	toast.add_theme_stylebox_override("normal", _panel_style(0.75))
	toast.modulate.a = 0.0
	root.add_child(toast)

	result_panel = PanelContainer.new()
	result_panel.set_anchors_preset(Control.PRESET_CENTER)
	result_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	result_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	result_panel.add_theme_stylebox_override("panel", _panel_style(0.88))
	result_panel.visible = false
	root.add_child(result_panel)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 14)
	result_panel.add_child(rv)
	result_label = Label.new()
	result_label.add_theme_font_size_override("font_size", RESULT_FONT)
	rv.add_child(result_label)
	result_buttons = HBoxContainer.new()
	result_buttons.alignment = BoxContainer.ALIGNMENT_END
	result_buttons.add_theme_constant_override("separation", 10)
	rv.add_child(result_buttons)
	var b1 := _button(result_buttons, "결과를 사진으로 저장", func(): take_photo(true))
	var b2 := _button(result_buttons, "닫기", func(): result_panel.visible = false)
	input.blockers.append_array([b1, b2])

	boot_note = Label.new() # 켜는 시간의 기록. "디버그"를 펴면 맨 아래에 보인다 (spinner.gd)
	boot_note.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	boot_note.grow_horizontal = Control.GROW_DIRECTION_BOTH
	boot_note.grow_vertical = Control.GROW_DIRECTION_BEGIN
	boot_note.offset_bottom = -6
	boot_note.offset_top = -6
	boot_note.mouse_filter = Control.MOUSE_FILTER_IGNORE
	boot_note.add_theme_font_size_override("font_size", 19)
	boot_note.add_theme_stylebox_override("normal", _panel_style(0.75))
	boot_note.visible = false
	root.add_child(boot_note)

	cal = Calendar.new()
	cal.setup(self)
	dates = DateUI.new()
	root.add_child(dates)
	dates.setup(self)
	shutter = Shutter.new()
	root.add_child(shutter)
	tips = TipsUI.new()
	root.add_child(tips)
	tips.setup(self)
	for c in [pause_ui, settings_ui]: root.move_child(c, -1) # 안내 글이 일시정지와 설정 위로 비치지 않게 한다

# 디버그 버튼들을 펴고 접는다 (사용자가 정함, 2026-12-28). 접으면 상태 글자까지 사라져 풍경과 미니맵만 남는다. 고른 것을 기억한다
# 조이스틱의 자리. 고른 것을 기억한다
func set_swap(v: bool) -> void:
	input.set_swapped(v)
	settings_ui.show_pick("조이스틱", "right" if v else "left")
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("view", "swapped", v)
	cfg.save(SETTINGS_PATH)

func set_debug(on: bool, save := false) -> void:
	debug_on = on
	debug_top.visible = _debug_wanted() # 재는 동안에는 남은 시간이 보여야 한다
	if not save: return
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("view", "debug", on)
	cfg.save(SETTINGS_PATH)

func _debug_wanted() -> bool:
	return (debug_on or (bench != null and bench.running)) and not at_title()

func _panel_style(alpha: float) -> StyleBoxFlat:
	return Look.panel(alpha)

func _button(parent: Control, text: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.focus_mode = Control.FOCUS_NONE
	b.pressed.connect(cb)
	parent.add_child(b)
	if parent.get_child_count() > 3: parent.add_theme_constant_override("separation", 10)
	return b

# 폰의 fps를 재는 길을 돈다 (scripts/bench.gd). 도는 동안 조작은 쓰지 않는다.
func start_bench() -> void:
	if bench and bench.running: return
	if bench == null:
		bench = Bench.new()
		bench.main = self
		add_child(bench)
		bench.finished.connect(_on_bench_done)
	result_panel.visible = false
	if title != null: title.plain()
	bench.start()

func _on_bench_done(r: Dictionary) -> void:
	if not at_title() and not testing(): cal.begin() # 재기 앞의 날짜로 돌아간다
	show_result(Bench.text(r))
	_update_hud(1.0)
	print("bench ", JSON.stringify(r))
	var f := FileAccess.open("user://bench-last.json", FileAccess.WRITE)
	if f: f.store_string(JSON.stringify(r, " "))

# 결과 창을 띄운다. 글이 길어서 창이 화면을 넘으면 들어올 때까지 글자를 줄인다: 넘치면 창의 왼쪽과 위가 잘려 읽을 수 없다
func show_result(text: String) -> void:
	result_label.text = text
	result_panel.visible = true
	var room: Vector2 = result_panel.get_viewport_rect().size * 0.98
	for px in range(RESULT_FONT, 11, -1):
		result_label.add_theme_font_size_override("font_size", px)
		var need := result_panel.get_combined_minimum_size()
		if need.x <= room.x and need.y <= room.y: break

# 사진: 지금 화면을 PNG로 저장한다. with_ui가 거짓이면 화면 위의 글과 버튼을 모두 빼고,
# 참이면 결과 창만 남기고 그 창의 버튼은 뺀다. 어디에 저장했는지는 save_picture가 정하고, 그 결과를 띄운다.
func take_photo(with_ui: bool) -> String:
	var shown := []
	if with_ui:
		for c in ui_root.get_children():
			if c != result_panel and c.visible:
				shown.append(c)
				c.visible = false
		result_buttons.modulate.a = 0.0
	else:
		ui_layer.visible = false
	for i in (2 if with_ui else 1): await RenderingServer.frame_post_draw
	var box := []
	var waited := _grab(box) # 참이면 게임을 세우고 받았다
	for c in shown: c.visible = true
	result_buttons.modulate.a = 1.0
	ui_layer.visible = true
	if not with_ui: shutter.flash(world.day_k)
	for i in 90:
		if not box.is_empty(): break
		await get_tree().process_frame
	if box.is_empty():
		show_toast("사진을 찍지 못했습니다")
		return ""
	var img: Image = box[0]
	var stamp := Time.get_datetime_string_from_system(false, false).replace("-", "").replace(":", "").replace("T", "-")
	var name := "herowalk-%s%s.png" % [stamp, "-bench" if with_ui else ""]
	if not with_ui:
		await _off(func():
			var small := img.duplicate() as Image
			small.resize(504, int(504.0 * img.get_height() / img.get_width()), Image.INTERPOLATE_TRILINEAR)
			box.append(small))
		shutter.show_picture(box[1])
	await _off(func(): 
		img.convert(Image.FORMAT_RGB8)
		box.append(img.save_png_to_buffer()))
	var r: Dictionary = await save_picture(box[-1], name)
	if with_ui or not r.ok or r.how == "app": show_toast(r.msg)
	else: shutter.done("갤러리에 저장했습니다")
	r["stalled"] = waited
	print("photo ", JSON.stringify(r))
	return r.path

# 긴 셈을 다른 일꾼에게 맡기고, 놀이를 이어 가며 기다린다
func _off(f: Callable) -> void:
	var job := WorkerThreadPool.add_task(f)
	while not WorkerThreadPool.is_task_completed(job): await get_tree().process_frame
	WorkerThreadPool.wait_for_task_completion(job)

# 방금 그린 화면을 box에 담는다. get_image()는 그래픽 칩이 다 그릴 때까지 게임을 세워서, 기다리지 않고 몇 장 뒤에 받는다
func _grab(box: Array) -> bool:
	var tex := get_viewport().get_texture()
	var rd := RenderingServer.get_rendering_device()
	if rd != null:
		var id := RenderingServer.texture_get_rd_texture(tex.get_rid())
		if id.is_valid():
			var f := rd.texture_get_format(id)
			if f.format == RenderingDevice.DATA_FORMAT_R8G8B8A8_UNORM:
				var got := func(data: PackedByteArray) -> void:
					var im := Image.create_from_data(f.width, f.height, false, Image.FORMAT_RGBA8, data)
					box.append(im)
				if rd.texture_get_data_async(id, 0, got) == OK: return false
	box.append(tex.get_image())
	return true

# 사진을 저장한다 (#26). 안드로이드에서는 갤러리에 보이도록 사진 모음(MediaStore)에 직접 넣는다.
# 예전에는 Pictures/HeroWalk 폴더에 파일로 썼는데, 폰에서 저장되지 않았다. Godot 4.8은 그런 경로를
# 사진 모음에 맡기지만 파일의 종류(image/png)를 알리지 않는다. 그래서 안드로이드의 사진 모음 API를
# 직접 부르고(JavaClassWrapper), 안 되면 다운로드 폴더, 그다음 앱의 폴더에 저장한다. (Claude가 정한 결정)
const PHOTO_STEP := 1 << 20 # 한 장에 쓰는 크기 (1 MB)
func save_picture(png: PackedByteArray, name: String) -> Dictionary:
	var tried := []
	if OS.get_name() == "Android":
		var e: String = await _save_mediastore(png, name)
		if e == "":
			return {"ok": true, "how": "mediastore", "path": "Pictures/%s/%s" % [PHOTO_ALBUM, name],
				"msg": "갤러리에 사진을 저장했습니다", "tried": tried}
		tried.append("사진 모음: " + e)
		var dl := OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS)
		if dl != "":
			var p := dl.path_join(name)
			e = _save_file(p, png)
			if e == "":
				return {"ok": true, "how": "download", "path": p, "msg": "사진 저장: 내 파일의 다운로드 폴더 (%s)" % name, "tried": tried}
			tried.append("다운로드: " + e)
	else:
		var pics := OS.get_system_dir(OS.SYSTEM_DIR_PICTURES)
		if pics != "":
			var d := pics.path_join(PHOTO_ALBUM)
			DirAccess.make_dir_recursive_absolute(d)
			var p := d.path_join(name)
			var e := _save_file(p, png)
			if e == "":
				return {"ok": true, "how": "file", "path": p, "msg": "사진 저장: " + p, "tried": tried}
			tried.append("사진 폴더: " + e)
	var up := OS.get_user_data_dir().path_join(name)
	var e2 := _save_file(up, png)
	return {"ok": e2 == "", "how": "app", "path": up, "tried": tried,
		"msg": "사진 폴더에 저장하지 못함(%s). 앱의 폴더에 저장: %s" % ["; ".join(tried), up]}

# 파일로 쓰고, 다시 읽어서 크기가 같은지 본다. 잘 되면 빈 글을, 아니면 까닭을 돌려준다.
func _save_file(path: String, data: PackedByteArray) -> String:
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f == null: return "열지 못함(%s)" % error_string(FileAccess.get_open_error())
	f.store_buffer(data)
	var err := f.get_error()
	f.close()
	if err != OK: return "쓰지 못함(%s)" % error_string(err)
	var back := FileAccess.get_file_as_bytes(path).size()
	if back != data.size(): return "다시 읽은 크기가 다름(%d/%d)" % [back, data.size()]
	return ""

# 안드로이드의 사진 모음에 PNG를 넣는다. 잘 되면 빈 글을, 아니면 까닭을 돌려준다.
func _save_mediastore(png: PackedByteArray, name: String) -> String:
	if not Engine.has_singleton("AndroidRuntime"): return "AndroidRuntime이 없음"
	var rt = Engine.get_singleton("AndroidRuntime")
	var activity = rt.getActivity()
	if activity == null: return _java_why("activity")
	var resolver = activity.getContentResolver()
	if resolver == null: return _java_why("getContentResolver")
	var media = JavaClassWrapper.wrap("android.provider.MediaStore$Images$Media")
	if media == null: return "MediaStore.Images.Media를 찾지 못함"
	var collection = media.getContentUri("external_primary")
	if collection == null: return _java_why("getContentUri")
	var cv_class = JavaClassWrapper.wrap("android.content.ContentValues")
	if cv_class == null: return "ContentValues를 찾지 못함"
	var values = cv_class.ContentValues()
	if values == null: return _java_why("ContentValues()")
	values.put("_display_name", name)
	values.put("mime_type", "image/png")
	values.put("relative_path", "Pictures/%s/" % PHOTO_ALBUM)
	var why := _java_why("")
	if why != "": return "ContentValues.put: " + why
	var item = resolver.insert(collection, values)
	if item == null: return _java_why("insert")
	var out = resolver.openOutputStream(item)
	if out == null: return _java_why("openOutputStream")
	# 한꺼번에 쓰면 그 장이 늦어져서, 장마다 조금씩 쓴다
	var at := 0
	while at < png.size():
		out.write(png.slice(at, at + PHOTO_STEP))
		at += PHOTO_STEP
		if at < png.size(): await get_tree().process_frame
	out.flush()
	out.close()
	return _java_why("")

# JavaClassWrapper가 잡아 둔 자바의 예외를 글로 바꾼다. 예외가 없으면 what이 비어 있을 때 빈 글을 돌려준다.
func _java_why(what: String) -> String:
	var ex = JavaClassWrapper.get_exception()
	if ex != null: return ("%s: " % what if what != "" else "") + str(ex.toString())
	return "%s가 null을 돌려줌" % what if what != "" else ""

var _toast_tw: Tween
func hush() -> void: # 떠 있는 안내 글을 지운다
	if _toast_tw: _toast_tw.kill()
	toast.modulate.a = 0.0

func show_toast(text: String) -> void:
	hush() # 앞의 글을 지우던 움직임이 새 글을 지우지 않게 한다
	toast.text = text
	toast.modulate.a = 1.0
	var tw := create_tween()
	_toast_tw = tw
	tw.tween_interval(3.0)
	tw.tween_property(toast, "modulate:a", 0.0, 0.8)

func _on_outfit() -> void:
	hero.use_rig("bare" if hero.outfit == "outfit" else "outfit", hero.kind)
	btn_outfit.text = "옷: 입음" if hero.outfit == "outfit" else "옷: 맨몸"

func _on_model() -> void:
	hero.use_rig(hero.outfit, "lod" if hero.kind == "full" else "full")
	btn_model.text = "모델: 원본" if hero.kind == "full" else "모델: 가벼운 판"

# 날씨: 구름 사이로 해가 나는 날과 흐린 날을 바꿔 본다 (world.gd의 MOODS)
func _on_mood() -> void:
	var to := "cloud" if world.mood == "sun" else "sun"
	if sea != null and sea.on: # 원해에서는 하늘이 천천히 덮이고, 바람과 너울이 뒤따라 커진다 (sea_weather.gd)
		world.turn_weather(to, SeaWeather.SKY_TIME)
		show_toast(sea.wx.news())
	else: world.apply_mood(to)
	_mood_label()

func _mood_label() -> void:
	btn_mood.text = "날씨: " + ("해" if world.mood == "sun" else (sea.wx.title() if sea != null and sea.on else "흐림"))

# 계절 (#33): 늦여름, 가을, 겨울, 봄을 차례로 바꿔 본다. 눈, 잎, 밭, 빛, 창고의 천장에 걸린 것이 함께 바뀐다 (world.gd의 set_season)
func _on_season() -> void:
	var all: Array = World.SEASONS
	world.set_season(all[(all.find(world.season) + 1) % all.size()])
	_season_label()
	if cal.on: cal.to_season(world.season)

func _season_label() -> void:
	btn_season.text = "계절: " + str(World.SEASON_NAMES[world.season])
	_mood_label() # 원해의 궂은 날은 계절마다 이름이 다르다

# 시각 (#37): 늦은 오후, 저녁, 밤, 아침, 낮으로 넘어가고, "흐름"이면 하루가 24분에 흐른다 (scripts/daylight.gd)
var time_pick := "late"
func _on_time() -> void:
	time_pick = Daylight.ORDER[(Daylight.ORDER.find(time_pick) + 1) % Daylight.ORDER.size()]
	world.skip_to(time_pick)
	_time_label()

func _time_label() -> void:
	btn_time.text = "시각: " + str(Daylight.NAMES[time_pick])

func _on_quality() -> void:
	Settings.next_level()
	_apply_quality()

# 달릴 때의 부드러움: 한 초에 그리는 장수 (pace.gd). 장수가 늘면 한 장에 쓸 시간이 줄어서, 자동 화질이 장수마다 따로 자리를 잡는다
const PACE_KEY := "pace" # 고른 장수. 예전 판의 "fps"는 읽지 않는다: 처음 값이 40이던 때의 것이라 모두 30에서 다시 시작한다
func _on_smooth() -> void:
	_set_smooth(Pace.ORDER[(Pace.ORDER.find(pace_pick) + 1) % Pace.ORDER.size()], true)

func _set_smooth(fps: int, save: bool) -> void:
	pace_pick = fps
	pace_note = ""
	pace_why = ""
	pace_ask = {}
	pace_bad = 0
	pace_ok = {"home": 0, "sea": 0}
	pace_try = -1
	if save: pace_cap = 0.0 # 버튼을 누르면 처음부터 다시 해 본다
	if pace_fps > 0:
		pace_fps = _pace_want()
		_pace_note()
	pace_ints.clear()
	if save:
		var cfg := ConfigFile.new()
		cfg.load(SETTINGS_PATH)
		cfg.set_value("view", PACE_KEY, fps)
		cfg.set_value("view", "cap", 0.0)
		cfg.save(SETTINGS_PATH)
		_reapply_pace()
		if Settings.level == "auto": _auto_start()
	_smooth_label()

# 지금 있는 곳에서 그릴 장수
func _pace_want() -> int:
	var at_sea: bool = sea != null and sea.on
	var ok: int = pace_ok["sea" if at_sea else "home"]
	if ok > 0: return ok
	if pace_pick <= 30: return 30
	if at_sea: return PACE_SEA
	return 30 if pace_pick == 40 and pace_cap > 0.0 and not Pace.fits(40.0, pace_cap) else pace_pick

func _pace_note() -> void:
	pace_note = "" if pace_fps == pace_pick else " → %d" % pace_fps
	if btn_smooth != null: _smooth_label()

# 원해로 나가거나 집에 돌아올 때 부른다(sea.gd). 화면이 어두운 동안이라 해상도가 바뀌는 것이 보이지 않는다
func place_pace() -> void:
	if pace_fps <= 0: return # 시험과 재기는 장수를 따로 정한다
	var was := pace_fps
	pace_fps = _pace_want()
	if pace_fps == was: return
	pace_bad = 0
	pace_try = -1
	pace_ints.clear()
	_pace_note()
	_reapply_pace()
	if Settings.level == "auto": _auto_start(SEA_SCALE if pace_fps == PACE_SEA and sea.on else render_scale * sqrt(float(was) / pace_fps))

# 지난번에 화면이 40장에 맞는 주사율로 올라가지 않아서 30장으로 시작했을 때: 켜고 3초 뒤에 120 Hz를 한 번 청하고, 2초 뒤에 올라갔으면 40장으로 바꾼다.
# 폰의 설정(삼성의 게임 부스터에 있는 게임 모션 부드러움 등)을 바꾼 뒤에 게임이 스스로 알아채게 한다. 올라가지 않으면 30을 다시 청한다
func _retry_cap() -> void:
	pace_try += 1
	if pace_try == 3:
		pace_ask = {"n": 1, "told": Pace.told, "mode": Pace.mode_hz}
		Pace.ask(Pace.WANT)
		pace_ask["err"] = Pace.ask_err
	if pace_try < 5: return
	pace_ask["got"] = screen_hz # 재기는 나중에 하므로, 청한 뒤의 값을 여기서 남긴다
	pace_try = -1
	if not Pace.fits(40.0, screen_hz):
		Pace.ask(30.0)
		return
	_keep_cap(0.0)
	place_pace()

func _keep_cap(hz: float) -> void:
	pace_cap = hz
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("view", "cap", hz)
	cfg.save(SETTINGS_PATH)

func _smooth_label() -> void:
	btn_smooth.text = "프레임: %d%s" % [pace_pick, pace_note]
	settings_ui.show_pick("프레임", str(pace_pick))

# 고른 장수를 고르게 낼 수 없으면 한 단계 낮춘다(60 → 40 → 30). 60 Hz로 도는 화면에서 40장은 17 ms와 33 ms를 오가고, GPU가 벅차면
# 늦은 장이 섞여서, 둘 다 낮은 장수보다 더 버벅인다. 자동 화질이 해상도를 낮출 틈은 먼저 준다
func _check_pace() -> void:
	screen_hz = Pace.screen()
	if pace_try >= 0 and not (bench and bench.running): _retry_cap()
	if pace_fps <= 30: return
	var fit := Pace.fits(pace_fps, screen_hz) or (pace_ints.size() >= 30 and pace_uneven() < 20.0) # 알려 준 주사율보다 잰 간격을 믿는다
	pace_bad = pace_bad + 1 if not fit or pace_uneven() > 50.0 else 0
	if not fit and pace_bad in [1, 4]: # 폰이 낮은 주사율을 답하면 곧바로 믿지 않고, 120 Hz를 청한 뒤 다시 본다
		if pace_ask.is_empty(): pace_ask = {"n": 0, "told": Pace.told, "mode": Pace.mode_hz}
		pace_ask.n += 1
		Pace.ask(Pace.WANT)
		pace_ask["err"] = Pace.ask_err
		pace_ints.clear()
	var floor_scale := Settings.level != "auto" or render_scale <= 0.501
	if pace_bad < (6 if not fit or floor_scale else 30): return
	var was := pace_fps
	pace_why = ("화면이 %.0f Hz에서 올라가지 않음" % screen_hz) if not fit else "고르지 않은 장 %d%%, 해상도 %d%%, GPU %.0f ms" % [
		int(pace_uneven()), int(round(render_scale * 100)), gpu_ms]
	if pace_fps == 40 and not fit and not sea.on: _keep_cap(screen_hz)
	pace_fps = 40 if pace_fps == 60 and Pace.fits(40.0, screen_hz) else 30
	pace_ok["sea" if sea.on else "home"] = pace_fps
	pace_bad = 0
	pace_ints.clear()
	_pace_note()
	# 한 장에 쓸 시간이 늘었으므로 해상도도 이 장수의 자리에서 다시 시작한다. 하지 않으면 40장에서 낮춘 배율과, 다시 올리지 않게 막는
	# 표시(auto_ceiling)가 남아서 30장에서도 50%에 머문다 (S24+의 0.1.144 결과)
	if Settings.level == "auto": _auto_start(render_scale * sqrt(float(was) / pace_fps))

func _scale_key() -> String:
	var k := "scale" if pace_fps <= 30 else ("scale%d" % pace_fps) + ("sea" if sea != null and sea.on else "")
	return k + "cool" if auto_cool else k

# 설정의 "화질": 시원하게와 선명하게
func set_cool(v: bool) -> void:
	auto_cool = v
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("view", "cool", v)
	cfg.save(SETTINGS_PATH)
	if Settings.level == "auto": _auto_start()

# 자동 화질: 지난번에 자리 잡은 배율에서 시작한다. 처음 켤 때는 가장 낮은 배율에서 시작해 천천히 올린다. 새로 고른 장수에는
# 30장에서 자리 잡은 배율을 한 장의 시간에 맞춰 낮춰 쓴다
# guess: 장수가 낮아질 때 지금의 배율에서 어림한 값. 이 장수에서 자리 잡은 적이 없을 때 쓴다
func _auto_start(guess := 0.0) -> void:
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	var base := AUTO_START if auto_cool else float(cfg.get_value("auto", "scale", AUTO_START))
	if pace_fps > 30: base = floorf(base * sqrt(30.0 / pace_fps) * 20.0 + 0.5) / 20.0
	if guess > 0.0: base = floorf(guess * 20.0 + 0.001) / 20.0
	render_scale = clampf(float(cfg.get_value("auto", _scale_key(), base)), 0.5, 1.0)
	auto_heavy = 0
	auto_light = 0
	auto_hold = 0.0
	auto_ceiling = 1.0
	_set_scale(render_scale)

func _apply_quality() -> void:
	var q := Settings.preset()
	world.apply_quality(q)
	render_scale = q.scale
	if Settings.level == "auto": _auto_start()
	else: _set_scale(render_scale)
	btn_quality.text = "화질: " + Settings.LABEL[Settings.level]
	# 피부의 빛 번짐(SSS)을 화질에 맞춰 켜고 끈다
	hero.set_sss(Settings.sss)

func _set_scale(s: float) -> void:
	var vp := get_viewport()
	vp.scaling_3d_scale = s
	vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_FSR if s < 0.99 else Viewport.SCALING_3D_MODE_BILINEAR
	# FSR의 선명화를 기본(0.2)보다 약하게 한다: 0.5배로 그려 키우는 폰에서 기본 선명화가 물결, 모래, 그림자의 잡음을
	# 화소 단위로 날 세워, 멈춰 서 있어도 화면이 자글자글 떨렸다(폰과 같은 조건에서 물의 깜박임이 절반이 됐다) (#27, Claude가 정한 결정)
	vp.fsr_sharpness = FSR_SHARPNESS
	# FSR은 텍스처를 더 선명한 밉맵에서 읽게 한다(-log2(1/비율)). 먼 숲과 물처럼 잔무늬가 깜박이는 셰이더는 이를 되돌린다.
	RenderingServer.global_shader_parameter_set("fsr_bias", -log(s) / log(2.0) if s < 0.99 else 0.0)

# 다른 일꾼이 걸어가는 길의 격자를 셈하는 동안 끄면, 셈이 읽던 땅이 먼저 사라져 비정상 종료된다. 끝나기를 기다린다
func _exit_tree() -> void:
	walker._finish()

func _process(dt: float) -> void:
	if not booted: return
	_track_pace()
	if pace_fps > 0: dt = clock.take(Time.get_ticks_usec(), pace_fps, screen_hz)
	if paused: return
	var t0 := Time.get_ticks_usec()
	step(minf(dt, 0.05))
	step_ms = (Time.get_ticks_usec() - t0) / 1000.0

# 화면에 나가는 프레임의 실제 간격: Godot이 넘기는 dt는 고르게 다듬어져서, 간격이 33/25/42 ms로 흔들려도 30 fps로
# 보인다. 실제 시계로 잰 간격이 목표(33.3 ms)에서 4.2 ms(120 Hz 화면의 반 칸) 넘게 벗어난 프레임의 몫을 최근 2초로 세어
# 화면 위에 띄운다. 흔들림이 보일 때 이 값이 오르면 프레임 간격 탓이다. (Claude가 정한 결정)
const PACE_N := 60
var step_ms := 0.0 # 게임의 계산(걸음, 식구, 바람, 하늘)에 든 시간. 재기가 모은다 (#26)
var pace_last_us := 0
var pace_ints: Array[float] = []
func _track_pace() -> void:
	var now := Time.get_ticks_usec()
	if pace_last_us > 0:
		pace_ints.append((now - pace_last_us) / 1000.0)
		if pace_ints.size() > PACE_N: pace_ints.pop_front()
	pace_last_us = now

func pace_uneven() -> float:
	if pace_ints.is_empty(): return 0.0
	var target := 1000.0 / Engine.max_fps if Engine.max_fps > 0 else 1000.0 / 30.0
	var off := 0
	for d in pace_ints:
		if absf(d - target) > 4.2: off += 1
	return 100.0 * off / pace_ints.size()

func _reapply_pace() -> void:
	if pace_fps > 0: Engine.max_fps = pace_fps

var wake := 0.0

func step(dt: float) -> void:
	# 집 안에는 볕 든 풀밭이 되비추는 빛이 없다. 바깥의 값을 그대로 쓰면 어두운 방에서 튜닉만 뿌옇게 떠 보였다 (독립 평가)
	hero.set_bounce(lerpf(world.bounce, 0.012, hero_in_k))
	var look := input.take_look()
	var stick := input.vector()
	if title != null: title.step(dt)
	if sea.on: sea.tick(dt)
	stick = walker.drive(dt, stick)
	if not ride.step(dt, stick) and not use.step(dt, stick) and not talk.step(dt, stick): hero.step(dt, stick, cam.yaw)
	interact.step(dt, not use.busy() and not ride.busy() and not talk.busy() and not (title != null and title.hush()) and not dates.busy())
	_use_ui(dt)
	tips.step(dt)
	world.wind_at = Vector2(hero.position.x, hero.position.z)
	world.tick(dt)
	cal.step(dt)
	_update_camera(dt, false, look)
	minimap.step(dt)
	sheet.step(dt)
	RenderingServer.global_shader_parameter_set("hero_pos", hero.position)
	# 물속에서 걸으면 다리 둘레에 물결이 퍼진다 (water.gdshader)
	wake = lerpf(wake, clampf(hero.speed / 1.2, 0.0, 1.0) * smoothstep(0.02, 0.13, hero.wade), 1.0 - exp(-dt * 2.5))
	RenderingServer.global_shader_parameter_set("hero_wake", wake)
	_update_auto(dt)
	_update_hud(dt)

func _press(i: int) -> void:
	if ride.busy(): ride.press(i)
	elif talk.busy(): talk.press(i)
	elif not use.busy(): interact.run(i)
	elif i == 0: use.press()
	else: use.press_sleep()

func _use_ui(dt: float) -> void:
	var l: Array = ["", ""]
	var title := ""
	if (bench and bench.running) or at_title(): pass
	elif ride.busy(): l = ride.labels()
	elif use.busy(): l = use.labels()
	elif talk.busy():
		l = talk.labels()
		title = talk.title()
	else:
		l = interact.labels()
		title = interact.title()
	act_ui.update(dt, title, l)
	var dk := maxf(use.dark, ride.dark)
	dark_rect.visible = dk > 0.0
	dark_rect.color.a = dk

# 카메라가 따라가는 자리 (#27 넷째 판, Claude가 정한 결정): 디딘 발을 땅에 고정하느라 몸은 발을 디디는 순간마다 한 프레임에
# 옆으로 1.4 cm, 앞뒤로 2.5 cm씩 튄다. 카메라가 이것을 따라가면 가까운 물과 땅이 걸음마다 좌우로 떨려 보인다.
# 그래서 걸음이 고르게 나아가는 빠르기(hero.pace)로 자리를 옮기고, 몸과의 차이는 천천히(FOLLOW_RATE) 메운다.
# 벽을 따라 미끄러질 때처럼 실제로 덜 나아가면 그 비율(follow_k)만큼 늦춘다.
const FOLLOW_RATE := 2.0
var follow := Vector2.ZERO
var follow_k := 1.0
var follow_rate := FOLLOW_RATE # 시험에서 바꾼다(--follow). 0보다 작으면 몸을 그대로 따라간다(넷째 판 앞)

func _follow(dt: float, snap: bool) -> Vector2:
	var h := Vector2(hero.position.x, hero.position.z)
	if snap or follow_rate < 0.0 or follow.distance_to(h) > 1.5:
		follow = h
		follow_k = 1.0
		return follow
	var k := clampf(hero.speed / hero.pace, 0.0, 1.1) if hero.pace > 0.5 else 1.0
	follow_k = lerpf(follow_k, k, 1.0 - exp(-dt * 2.0))
	follow += Vector2(sin(hero.yaw), cos(hero.yaw)) * hero.pace * follow_k * dt
	# 서 있을 때는 빨리 맞춘다: 떨림을 만드는 걸음이 없다
	var rate := lerpf(6.0, follow_rate, clampf(hero.w.walk + hero.w.run, 0.0, 1.0))
	# 출발하거나 돌아설 때처럼 걸음의 튐(5 cm쯤)보다 크게 벌어지면 빨리 맞춘다: 카메라가 보는 곳이 벽 속에 들지 않게 한다
	rate = lerpf(rate, 12.0, smoothstep(0.06, 0.25, follow.distance_to(h)))
	follow = follow.lerp(h, 1.0 - exp(-dt * rate))
	return follow

# 카메라가 내려갈 수 있는 가장 낮은 높이: 땅과 물의 위. 물 위에서 해변을 볼 때 카메라가 물속으로 들어가지 않는다
func _cam_floor(p: Vector3) -> float:
	if sea.on: return sea.height(Vector2(p.x, p.z)) + 0.55
	return maxf(world.height(p.x, p.z), 0.0) + CAM_GROUND

func _update_camera(dt: float, snap := false, look := {"x": 0.0, "y": 0.0, "zoom": 1.0}) -> void:
	var px := 720.0 / maxf(get_viewport().get_visible_rect().size.y, 1.0) # 화면의 크기와 상관없이 같은 빠르기로 돈다
	cam_look = absf(look.x) + absf(look.y)
	if not talk.busy():
		cam.yaw -= look.x * 0.0065 * px
		cam.pitch = clampf(cam.pitch + look.y * 0.004 * px, PITCH_MIN, 1.1)
		cam.dist = clampf(cam.dist * look.zoom, 2.0, cam_far)
	var at := _follow(dt, snap)
	var want := Vector3(at.x, hero.position.y + 1.1, at.y)
	if use.cam_k > 0.001 and use.spot != null: use_focus = use.spot
	if use.cam_k > 0.001: want = want.lerp(use_focus.focus, use.cam_k) # 앉거나 누우면 몸을 본다
	else: use_focus = {}
	cam.target = want if snap else cam.target.lerp(want, 1.0 - exp(-dt * 9.0))
	if ride.phase in ["go", "out"]: cam.target = ride.eye # 배는 고르게 나아가므로 늦추지 않고 그대로 따라간다
	# 집 안에서는 카메라를 조금 당기고 조금 높여서, 좁은 칸에서도 주인공의 어깨 너머로 방을 내려다보게 한다
	var in_k := 1.0 if hero.inside else 0.0
	hero_in_k = in_k if snap else lerpf(hero_in_k, in_k, 1.0 - exp(-dt * 2.0))
	var dist: float = lerpf(cam.dist, minf(cam.dist, INDOOR_DIST), hero_in_k)
	var pitch: float = cam.pitch + INDOOR_PITCH * hero_in_k
	if use.cam_k > 0.001:
		if use_focus.kind == "lie": pitch = lerpf(pitch, maxf(pitch, LIE_PITCH), use.cam_k) # 머리맡과 발치의 널에 가리지 않게 위에서 본다
		if use_focus.has("dist"): dist = lerpf(dist, use_focus.dist, use.cam_k)
		if use_focus.has("cam_yaw") and use.cam_turn > 0.0:
			var tk := 1.0 - exp(-dt * 4.0)
			cam.yaw += wrapf(use_focus.cam_yaw - cam.yaw, -PI, PI) * tk
			cam.pitch = lerpf(cam.pitch, float(use_focus.pitch) - INDOOR_PITCH, tk)
	if sea != null and sea.on: dist += ride.back
	var orbit := maxf(pitch, PITCH_ORBIT_MIN)
	var tilt := orbit - pitch # 자리를 더 내리지 않고 고개만 드는 각
	var c := cos(orbit)
	var p: Vector3 = cam.target + Vector3(sin(cam.yaw) * c, sin(orbit), cos(cam.yaw) * c) * dist
	if sea != null and sea.on: p.y += ride.rise # 뒤에서 솟는 큰 파도보다 높이 선다
	# 카메라가 집 속으로 들어가지 않게 당긴다. 당길 때는 바로, 물러날 때는 천천히 움직인다.
	var clear := world.camera_clear(cam.target, p)
	cam_clear = clear if (snap or clear < cam_clear) else lerpf(cam_clear, clear, 1.0 - exp(-dt * 3.0))
	p = cam.target.lerp(p, cam_clear)
	# 카메라가 땅 속으로 들어가지 않게 한다. 올려다볼 때는 주인공 쪽으로 당기고, 그래도 막히면 위로 민다.
	var k := 1.0
	while k > 0.3:
		var q: Vector3 = (cam.target as Vector3).lerp(p, k)
		if q.y >= _cam_floor(q): break
		k -= 0.05
	cam_ground = k if snap else (k if k < cam_ground else lerpf(cam_ground, k, 1.0 - exp(-dt * 3.0)))
	p = cam.target.lerp(p, cam_ground)
	p.y = maxf(p.y, _cam_floor(p))
	if p.distance_squared_to(cam.target) < 1e-4: p = cam.target + Vector3(sin(cam.yaw), 0.0, cos(cam.yaw)) * 0.05 # 벽에 막혀 물러날 곳이 없을 때
	camera.look_at_from_position(p, cam.target)
	if tilt > 0.0: camera.rotate_object_local(Vector3.RIGHT, tilt)
	if talk.cam_on: # 사람에게 집중하는 동안에는 어깨 너머나 얼굴 가까이로 간다
		if snap: talk.cancel()
		else:
			talk.aim(dt, look)
			p = camera.position
	if sea != null and sea.on:
		if ride.nod != 0.0: camera.rotate_object_local(Vector3.RIGHT, ride.nod) # 큰 파도를 넘을 때 배를 따라 고개를 조금 들고 숙인다
		sea.follow(camera)
		indoor_k = 0.0
		world.env.tonemap_exposure = world.exposure_out * float(Sea.EXPOSURE.get(world.season, 1.0))
		world.env.adjustment_saturation = world.saturation_out
		world.env.adjustment_contrast = world.contrast_out
		return
	if world.bare: return
	world.update_reflection(camera)
	world.update_grass(p)
	world.farm.update(p)
	world.crops.update(p, world.grass_level)
	world.animals.step(dt, hero.position, p)
	world.people.step(dt, hero.position, p)
	if world.foot_shade != null: world.foot_shade.step(hero, p)
	var want_in := 1.0 if world.camera_inside(p) or world.yard.room_of(p) != null else 0.0
	indoor_k = want_in if snap else lerpf(indoor_k, want_in, 1.0 - exp(-dt * 2.5))
	world.env.tonemap_exposure = lerpf(world.exposure_out, EXPOSURE_IN / world.hall_k * lerpf(EXPOSURE_NIGHT_IN, 1.0, smoothstep(0.12, 0.75, world.day_k)), indoor_k)
	world.env.adjustment_saturation = lerpf(world.saturation_out, SATURATION_IN, indoor_k)
	world.env.adjustment_contrast = lerpf(world.contrast_out, CONTRAST_IN, indoor_k)

# 한 프레임을 그리는 GPU 시간(ms): 화면과, 물에 비친 그림을 합친 것이다. 0.1.88까지는 비친 그림이 빠져 있었다
func gpu_now() -> float:
	var ms := RenderingServer.viewport_get_measured_render_time_gpu(get_viewport().get_viewport_rid())
	if ms > 0.0 and world.refl_vp != null and world.refl_vp.render_target_update_mode == SubViewport.UPDATE_ALWAYS:
		ms += RenderingServer.viewport_get_measured_render_time_gpu(world.refl_vp.get_viewport_rid())
	return ms

func _update_auto(dt: float) -> void:
	var ms := gpu_now()
	if ms > 0.0:
		gpu_acc += ms
		gpu_n += 1
	auto_t += dt
	auto_hold += dt
	if auto_t < 1.0: return
	auto_t = 0.0
	if pace_fps > 0: _check_pace()
	_reapply_pace()
	if gpu_n > 0:
		gpu_ms = gpu_acc / gpu_n
	gpu_acc = 0.0
	gpu_n = 0
	if Settings.level != "auto" or (bench and bench.probing): return
	var fps := Engine.get_frames_per_second()
	var goal := float(pace_fps if pace_fps > 0 else 30)
	var heavy := gpu_ms > (COOL_HIGH if auto_cool else AUTO_HIGH) * 1000.0 / goal if gpu_ms > 0.0 else fps < goal * 0.9 # GPU 시간을 잴 수 없는 기기에서는 fps를 본다
	var light := gpu_ms > 0.0 and gpu_ms < (COOL_LOW if auto_cool else AUTO_LOW) * 1000.0 / goal and fps >= goal * 0.96
	auto_heavy = auto_heavy + 1 if heavy else 0
	auto_light = auto_light + 1 if light else 0
	if auto_hold < (4.0 if gpu_ms > 950.0 / goal else AUTO_HOLD_S): return # 한 장의 시간을 넘길 만큼 무거우면 기다리지 않고 낮춘다
	var s := render_scale
	if auto_heavy >= AUTO_DOWN_S:
		s -= 0.05
		auto_ceiling = s
	elif auto_light >= AUTO_UP_S and hero.speed > 0.5 and s + 0.05 <= auto_ceiling + 0.001:
		s += 0.05
	s = clampf(s, 0.5, 1.0)
	if absf(s - render_scale) < 0.001: return
	render_scale = s
	_set_scale(render_scale)
	auto_hold = 0.0
	auto_heavy = 0
	auto_light = 0
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("auto", _scale_key(), render_scale)
	cfg.save(SETTINGS_PATH)

# 소리 (#38). 켜고 끈 것을 기억한다. 시험에서는 --test=sound일 때만 켠다
var sound: Soundscape
func _start_sound() -> void:
	var quiet := false
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--test=") and not a in ["--test=sound", "--test=voice"]: quiet = true
	if quiet:
		btn_sound.text = "소리: 끔"
		return
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	sound = Soundscape.new()
	sound.on = bool(cfg.get_value("sound", "on", true))
	add_child(sound)
	sound.setup(self)
	btn_sound.text = "소리: " + ("켬" if sound.on else "끔")

func _on_sound() -> void:
	if sound == null: return
	sound.set_on(not sound.on)
	btn_sound.text = "소리: " + ("켬" if sound.on else "끔")
	settings_ui.show_pick("소리", "on" if sound.on else "off")
	var cfg := ConfigFile.new()
	cfg.load(SETTINGS_PATH)
	cfg.set_value("sound", "on", sound.on)
	cfg.save(SETTINGS_PATH)

func _update_hud(dt: float) -> void:
	hud_t += dt
	if hud_t < 0.5: return
	hud_t = 0.0
	if debug_top.visible != _debug_wanted(): set_debug(debug_on)
	if bench and bench.running:
		status_label.text = bench.progress()
		return
	var win := DisplayServer.window_get_size()
	status_label.text = "%s %.1f m/s   %d fps   고르지 않은 간격 %d%%   GPU %.0f ms   %d×%d의 %d%%" % [
		use.state_text() if use.state_text() != "" else LABEL[hero.state], hero.speed, Engine.get_frames_per_second(), int(round(pace_uneven())), gpu_ms, win.x, win.y, int(round(render_scale * 100))]
	boot_note.visible = debug_top.visible and Spinner.marks.size() > 1
	if boot_note.visible: boot_note.text = Spinner.note() + "\n화면 %.0f Hz, 장수 %d%s, %s" % [screen_hz, pace_fps, " (%s)" % pace_why if pace_why != "" else "", Spinner.saved + ", " + Spinner.keep.word()]
