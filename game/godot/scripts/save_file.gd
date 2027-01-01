class_name SaveFile
# 놀이의 저장 (#103). 칸(section)마다 사전 하나를 적는다. 다른 것을 저장하려면 write("칸의 이름", {...})로 자기 칸을 더한다.
# - 설정(settings.cfg)과 다른 파일이다. 새 게임을 만들 때 이 파일만 지우면 된다.
# - 쓰다가 앱이 꺼져도 앞의 저장이 남게, 옆 파일에 쓴 뒤 이름을 바꾼다. 깨졌거나 모르는 판이면 없는 것으로 본다.

const VERSION := 1
static var path := "user://save.cfg"

static func _load() -> ConfigFile:
	var c := ConfigFile.new()
	if c.load(path) != OK or int(c.get_value("save", "version", 0)) != VERSION: return ConfigFile.new()
	return c

static func read(section: String) -> Dictionary:
	var c := _load()
	var d := {}
	if c.has_section(section):
		for k in c.get_section_keys(section): d[k] = c.get_value(section, k)
	return d

static func write(section: String, d: Dictionary) -> bool:
	var c := _load()
	c.set_value("save", "version", VERSION)
	for k in d: c.set_value(section, k, d[k])
	var tmp := path + ".tmp"
	if c.save(tmp) != OK: return false
	return DirAccess.rename_absolute(ProjectSettings.globalize_path(tmp), ProjectSettings.globalize_path(path)) == OK
