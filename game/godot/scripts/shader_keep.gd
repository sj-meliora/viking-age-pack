class_name ShaderKeep
extends RefCounted
# 폰이 저장해 둔, 준비한 셰이더의 파일(user://vulkan/*.cache)을 지킨다 (#100, Claude가 정한 결정).
# 엔진(4.8)은 저장할 때 "지금의 크기 - 읽었을 때의 크기"를 부호 없는 수로 센다(rendering_device.cpp의 update_pipeline_cache). S24+의
# 드라이버는 읽은 것을 빼고 새로 만든 것만 세어 주는 것으로 보인다. 그러면 뺄셈이 아주 큰 수가 되어, 엔진이 온전한 파일(16.9 MB)을 켜자마자
# 작은 것(1.0 MB)으로 덮어쓴다. 그래서 한 번 걸러 한 번씩 켜는 데 30~55초가 걸렸다 (0.1.224의 기록: 38초, 5초, 30초).
#
# 파일의 상태만으로 다음에 할 일을 정한다. 읽기 전용이면 엔진은 읽기만 하고 덮어쓰지 못한다.
#   잠김, 내용 있음: 온전한 것이다(USE). 그대로 쓴다. 그런데도 켜는 데 오래 걸렸으면(앱이나 드라이버가 바뀌었다) 비운다
#   잠김, 비었음: 아무것도 없이 시작했다(BUILD). 풀어서 엔진이 채우게 하고, 앱이 뒤로 갈 때 잠근다
#   풀림: 처음 설치했으면 BUILD, 아니면 무엇이 들었는지 모르므로(DIRTY) 앱이 뒤로 갈 때 비운다. 다음에 온전히 새로 만든다

enum {NONE, USE, BUILD, DIRTY}
const LOCKED := 256   # 0400: 읽기만
const OPEN := 384     # 0600
const STALE := 0.6    # 잠근 것을 읽고도 처음 만들 때의 이 몫보다 오래 걸렸으면 낡았다

var dir := "user://vulkan"
var mode := NONE
var path := ""
var size0 := 0        # 켤 때의 크기
var cold := 0.0       # 아무것도 없이 켰을 때 걸린 시간(초). 기록에서 읽는다
var full := false     # 메인 화면 뒤의 미리 보기까지 끝나서 다 모였다 (title_ui.gd)
var took := 0.0       # 이번에 켠 시간(초). 다 켤 때까지 0

func start(first_run: bool) -> void:
	mode = NONE
	path = ""
	if not DirAccess.dir_exists_absolute(dir): return
	for f in DirAccess.get_files_at(dir):
		if f.ends_with(".cache"): path = dir.path_join(f)
	if path == "":
		mode = BUILD if first_run else DIRTY # 엔진이 이제 만든다. 이름은 뒤로 갈 때 찾는다
		return
	size0 = size()
	if locked():
		if size0 > 0: mode = USE
		else:
			mode = BUILD
			FileAccess.set_unix_permissions(path, OPEN)
	else: mode = BUILD if first_run else DIRTY

func size() -> int:
	var f := FileAccess.open(path, FileAccess.READ) if path != "" else null
	return f.get_length() if f != null else 0

func locked() -> bool:
	return FileAccess.get_unix_permissions(path) & 146 == 0 # 0222: 누구도 쓰지 못한다

# 앱이 뒤로 갈 때 부른다. 폰에서 앱을 닫으면 늘 이것이 먼저 온다
func leave() -> void:
	if mode == NONE: return
	if path == "":
		for f in DirAccess.get_files_at(dir): if f.ends_with(".cache"): path = dir.path_join(f)
		if path == "": return
	match mode:
		BUILD:
			if full and took > 0.0 and size() > 0: FileAccess.set_unix_permissions(path, LOCKED)
			else: _empty() # 다 모으기 전에 닫았다
		USE: if cold > 0.0 and took > cold * STALE: _empty()
		DIRTY: _empty()

# 앞으로 돌아왔다. 만들던 중이면 이어서 채우게 한다
func back() -> void:
	if mode == BUILD and path != "" and size() > 0: FileAccess.set_unix_permissions(path, OPEN)
	elif mode == BUILD: mode = DIRTY # 비운 뒤로는 온전히 모이지 않는다

func _empty() -> void:
	FileAccess.set_unix_permissions(path, OPEN)
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f != null: f.close()
	FileAccess.set_unix_permissions(path, LOCKED)

func word() -> String:
	return ["없음", "읽음", "만드는 중", "다시 만들 예정"][mode]
