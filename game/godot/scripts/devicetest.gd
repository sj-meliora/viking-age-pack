extends Node
# 기기 시험: 안드로이드 기기나 에뮬레이터에서만 확인할 수 있는 것을 시험한다.
# 명령줄에 --device-test=photo 가 있을 때만 붙는다 (main.gd). 결과는 "DEVICE_TEST {...}" 한 줄로 찍어서
# CI(.github/workflows/hero-walk-device.yml)가 logcat에서 읽는다. 화면은 그대로 두어서 CI가 화면을 찍을 수 있게 한다.

var main

func _ready() -> void:
	# 땅과 숲, 물은 그리지 않는다. 시험할 것은 사진의 저장이고, 에뮬레이터의 호환 렌더러는 땅의 셰이더(유니폼이 한도를 넘는다)를
	# 번역하다 에뮬레이터째 죽는 것으로 보인다(실행 51156643793, 앱을 띄우고 1분쯤 뒤). 화면에는 하늘과 단추만 남는다.
	# 고리: 게임의 스레드를 통째로 멈춘 동안 CI가 화면을 여러 번 찍는다 (tools/device_test.sh, #100)
	OS.delay_msec(2000)
	Spinner.check()
	print("SPINNER_BLOCK on=%s why=%s" % [Spinner.on, Spinner.why])
	OS.delay_msec(25000)
	print("SPINNER_END")
	main.world.visible = false
	main.hero.visible = false
	await Spinner.hide_ring()
	await get_tree().create_timer(6.0).timeout
	for i in 2: await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	var png := img.save_png_to_buffer()
	var r := {"os": OS.get_name(), "png_bytes": png.size(), "size": [img.get_width(), img.get_height()],
		"pictures_dir": OS.get_system_dir(OS.SYSTEM_DIR_PICTURES), "downloads_dir": OS.get_system_dir(OS.SYSTEM_DIR_DOWNLOADS)}
	if r.pictures_dir == "" or r.downloads_dir == "":
		print("DEVICE_TEST ", JSON.stringify(r)) # 사진과 다운로드 폴더가 없는 기기(화면 없는 리눅스 등)에서는 쓰지 않는다
		return
	# 1. 예전 방법: Pictures/HeroWalk 폴더를 만들고 Image.save_png로 쓴다
	var old_dir: String = r.pictures_dir.path_join(main.PHOTO_ALBUM)
	r["old_mkdir"] = error_string(DirAccess.make_dir_recursive_absolute(old_dir))
	var old_path := old_dir.path_join("devtest-old.png")
	r["old_save_png"] = error_string(img.save_png(old_path))
	r["old_exists"] = FileAccess.file_exists(old_path)
	r["old_read_back"] = FileAccess.get_file_as_bytes(old_path).size()
	# 2. 사진 모음(MediaStore)에 직접 넣기
	var e: String = await main._save_mediastore(png, "devtest-mediastore.png")
	r["mediastore"] = "OK" if e == "" else e
	# 3. 다운로드 폴더에 파일로 쓰기
	e = main._save_file(r.downloads_dir.path_join("devtest-download.png"), png)
	r["download"] = "OK" if e == "" else e
	# 4. 게임의 "사진" 버튼과 같은 길
	var path: String = await main.take_photo(false)
	r["take_photo"] = path
	# 5. 화면의 주사율: 알려진 값과 모드를 읽고, 그리는 창에 120 Hz를 청할 수 있는가 (#26)
	Pace.screen()
	r["hz"] = [Pace.told, Pace.mode_hz, Pace.rates()]
	r["hz_ask"] = "OK" if Pace.ask(Pace.WANT) else Pace.ask_err
	await get_tree().create_timer(1.0).timeout
	Pace.screen()
	r["hz_after"] = [Pace.told, Pace.mode_hz]
	print("DEVICE_TEST ", JSON.stringify(r))

# 끝내기의 시험: 결과를 적은 뒤 뒤로 갔다가 다시 앞에 오면 스스로 끝낸다. 앱이 남아 있지 않은지는 tools/device_test.sh가 본다
var _left := false
func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED: _left = true
	elif what == NOTIFICATION_APPLICATION_RESUMED and _left:
		print("QUIT_TEST")
		get_tree().quit()
