class_name TalkLines
extends RefCounted
# 말 걸기의 대사 (#83, #84): 표(data/talk.json)에서 그때에 맞는 대화를 고르고, 한 줄씩 넘기고, 대답을 기다린다.
# 화면과 카메라는 모른다. 자막은 subtitle.gd, 카메라와 사람은 talk.gd가 맡는다. (Claude가 정한 결정)
#
# 표와 사람이 읽는 대본(game/design/talk-script.md)은 tools/make_talk.py가 만든다. 표의 대화 하나:
#   id, who(상대), act(고른 일: greet, chat), when(조건. 없으면 언제나): {"time": [..], "season": [..], "in": 집 안인지}
#   lines: 줄의 목록 {"id": 소리 파일의 이름이 될 번호, "by": "hero"나 상대, "text": 대사, "tone": 말투의 지시}
#   ask: 대답 [{"text": 버튼의 글, "lines": 그 뒤의 줄}] (둘까지, 없어도 된다)

const PATH := "res://data/talk.json"
const HEAD_S := 0.8       # 한 줄이 떠 있는 시간: 눈이 자막으로 가는 시간에, 글자(띄어쓰기를 뺀 음절)마다의 시간을 더한다
const PER := 0.115
const LEAST := 1.7
const GAP := 0.22         # 줄과 줄 사이에 비우는 시간(초). 자막이 사라졌다가 나타나 말하는 사람이 바뀐 것이 보인다
const HOLD := 0.3         # 줄이 뜨자마자 누른 것은 앞의 줄을 넘기려던 것으로 보고 듣지 않는다
const ASK_S := 0.35       # 대답의 버튼이 뜨기까지. "돌아가기"를 누르려던 손가락이 대답을 고르지 않게 한다
const RESUME := 90.0      # 끊긴 이야기를 이만큼 안에 다시 걸면 끊긴 줄부터 잇는다(초)

var talks := []
var voice: Voice
var rng := RandomNumberGenerator.new()
var used := {}            # 대화의 id -> 마지막으로 고른 차례
var turn := 0
var clock := 0.0
var cuts := {}            # 끊긴 이야기: 상대 -> 그때의 자리
var on := false           # 대화가 이어지는 중 (대답을 기다리는 동안도)
var talk := {}
var lines := []
var i := 0
var t := 0.0
var asked := false        # 대답을 고른 뒤 (한 대화에서 한 번만 묻는다)

func _init() -> void:
	rng.randomize()
	talks = JSON.parse_string(FileAccess.get_file_as_string(PATH)).talks

static func fits(k: Dictionary, now: Dictionary) -> bool:
	var c: Dictionary = k.get("when", {})
	return (not c.has("time") or now.time in c.time) and (not c.has("season") or now.season in c.season) and (not c.has("in") or now["in"] == c["in"])

# 쓰지 않은 것이나 가장 오래전에 쓴 것을 고른다. 쓰지 않은 것이 여럿이면 조건이 붙은 것(지금에 더 맞는 말)을 먼저 한다
func pick(who: String, act: String, now: Dictionary) -> Dictionary:
	var best := {}
	var low := INF
	for k in talks:
		if k.who != who or k.act != act or not fits(k, now): continue
		var s: float = used.get(k.id, -1 if k.has("when") else 0) + rng.randf() * 0.5
		if s < low:
			low = s
			best = k
	return best

# 대화를 시작한다. 할 말이 없으면 거짓이다
func begin(who: String, act: String, now: Dictionary) -> bool:
	var c: Dictionary = cuts.get(who, {})
	if act == "chat" and not c.is_empty():
		cuts.erase(who)
		if clock - c.at < RESUME and fits(c.talk, now):
			talk = c.talk
			lines = c.lines
			i = c.i
			asked = c.asked
			t = 0.0
			on = true
			return true
	talk = pick(who, act, now)
	on = not talk.is_empty()
	if not on: return false
	turn += 1
	used[talk.id] = turn
	lines = talk.lines
	i = 0
	t = 0.0
	asked = false
	return true

# 말을 끊는다. 이야기는 어디에서 끊겼는지 남겨 둔다
func cut() -> void:
	if on and talk.act == "chat": cuts[talk.who] = {"talk": talk, "lines": lines, "i": i, "asked": asked, "at": clock}
	on = false

# 소리가 있는 줄은 소리의 길이만큼, 없는 줄은 글의 길이만큼 떠 있다
func secs(line: Dictionary) -> float:
	var v := voice.secs(line) if voice != null else 0.0
	return maxf(v + Voice.TAIL, 1.3) if v > 0.0 else read_secs(line) # "Busy?"처럼 짧은 말도 자막을 읽을 시간은 남긴다

static func read_secs(line: Dictionary) -> float:
	return maxf(HEAD_S + PER * String(line.text).replace(" ", "").length(), LEAST)

func _can_ask() -> bool:
	return not asked and talk.has("ask")

func waiting() -> bool:
	return on and i == lines.size() - 1 and _can_ask() and t >= secs(lines[i])

func answers() -> Array:
	return talk.ask if waiting() and t >= secs(lines[i]) + ASK_S else []

func answer(k: int) -> void:
	var a := answers()
	if k >= a.size(): return
	asked = true
	lines = a[k].lines
	i = 0
	t = -GAP

# 지금 보일 줄. 줄 사이의 빈 때와 대화가 끝난 뒤에는 비어 있다
func line() -> Dictionary:
	return lines[i] if on and t >= 0.0 and (waiting() or t < secs(lines[i])) else {}

# 화면을 눌러 다음 줄로 넘긴다
func skip() -> void:
	if line().is_empty() or waiting() or t < HOLD: return
	t = secs(lines[i])
	if not waiting(): _next()

func _next() -> void:
	i += 1
	t = -GAP
	if i >= lines.size(): on = false

func step(dt: float) -> void:
	clock += dt
	if not on: return
	t += dt
	if t >= secs(lines[i]) and not waiting(): _next()
