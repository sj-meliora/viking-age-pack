class_name Voice
extends Node
# 말 걸기의 목소리 (#73, #86). 소리는 pipeline/sound/make_voice.py가 만들고, 줄마다의 글과 길이는 data/voice.json에 있다.
# 수치와 방법은 Claude가 정한 결정이다.
# - 자리가 없는 소리로 들려준다. 이야기하는 동안 두 사람의 거리는 바뀌지 않는데 카메라는 돈다. 자리를 주면 카메라를 돌릴 때마다 말소리가 좌우로 옮겨 간다.
# - 말하는 동안 바깥과 화덕의 소리를 조금 낮춘다. soundscape.gd가 정하는 크기는 두고, 줄에 붙인 효과로만 낮춘다.
# - 상대의 줄에만 영어 음성이 있고, 자막은 한국어다. 주인공의 줄은 글만 나온다 (사용자가 정함).
# - 대사가 대본과 다른 줄은 들려주지 않는다. 대본을 고치고 소리를 다시 만들지 않으면 글만 나온다.

const DIR := "res://assets/voice/"
const BOOK := "res://data/voice.json"
const TAIL := 0.30     # 말이 끝나고 자막이 남아 있는 시간(초)
const OUT := 0.10      # 끊을 때 잦아드는 시간(초)
const DUCK := -13.0    # 말하는 동안 다른 소리를 낮추는 정도(dB)
const DUCK_IN := 0.15  # 말하기 전에 낮추는 시간(초)
const DUCK_OUT := 0.9  # 말이 끝난 뒤 돌아오는 시간(초)

var main
var book := {}
var players: Array[AudioStreamPlayer] = []
var now := 0             # 지금 말하는 쪽. 다른 하나는 끊긴 말이 잦아드는 데 쓴다
var id := ""
var ducks: Array[AudioEffectAmplify] = []
var duck := 0.0          # 낮춘 정도 (0~1)
var talking := false     # 대화가 이어지는 중. 줄 사이에서 다른 소리가 오르내리지 않게 한다

func setup(m) -> void:
	main = m
	if FileAccess.file_exists(BOOK): book = JSON.parse_string(FileAccess.get_file_as_string(BOOK)).lines

# 그 줄의 소리의 길이(초). 소리가 없으면 0이다
func secs(line: Dictionary) -> float:
	var b: Dictionary = book.get(line.id, {})
	return float(b.secs) if b.get("said", "") == line.get("en", "-") and ResourceLoader.exists(DIR + line.id + ".ogg") else 0.0

func _ready() -> void:
	for i in 2:
		var p := AudioStreamPlayer.new()
		add_child(p)
		players.append(p)

# 소리의 갈래는 soundscape.gd가 만든 뒤에야 있다. "소리: 끔"이면 World와 함께 조용해진다
func _wire() -> bool:
	if not ducks.is_empty(): return true
	if main.sound == null or AudioServer.get_bus_index("Outside") < 0: return false
	var i := AudioServer.bus_count
	AudioServer.add_bus(i)
	AudioServer.set_bus_name(i, "Voice")
	AudioServer.set_bus_send(i, "World")
	for p in players: p.bus = "Voice"
	for b in ["Outside", "Hearth"]:
		var a := AudioEffectAmplify.new()
		AudioServer.add_bus_effect(AudioServer.get_bus_index(b), a)
		ducks.append(a)
	return true

# 지금 보이는 줄을 말한다. 줄이 바뀌거나 사라지면 말도 끊는다
func follow(line: Dictionary, on: bool) -> void:
	talking = on and not book.is_empty()
	var want: String = line.get("id", "")
	if want == id: return
	id = want
	var p := players[now]
	if p.playing:
		var tw := create_tween()
		tw.tween_property(p, "volume_db", -60.0, OUT)
		tw.tween_callback(p.stop)
		now = 1 - now
		p = players[now]
	if want == "" or secs(line) <= 0.0 or not _wire(): return
	p.stop()
	p.stream = load(DIR + want + ".ogg")
	p.volume_db = 0.0
	p.play()

func _process(dt: float) -> void:
	if ducks.is_empty(): return
	duck = move_toward(duck, 1.0 if talking else 0.0, dt / (DUCK_IN if talking else DUCK_OUT))
	for a in ducks: a.volume_db = DUCK * smoothstep(0.0, 1.0, duck)
