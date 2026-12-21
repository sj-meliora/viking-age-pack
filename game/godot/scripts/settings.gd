extends Node
# 화질 설정 (자동 로드: Settings). 단계는 Claude가 정한 결정이다. (game/README.md)
#
# 자동: 그리는 해상도의 배율을 0.5~1.0 사이에서 고쳐 가며, 한 프레임을 그리는 GPU 시간이
#       30 fps의 한 프레임(33 ms)보다 넉넉히 짧게(27 ms 아래) 머물게 한다. 효과는 "높음"과 같다.

const LEVELS := ["auto", "high", "medium", "low"]
const LABEL := {"auto": "자동", "high": "높음", "medium": "보통", "low": "낮음"}
const PRESETS := {
	"high": {"scale": 1.0, "grass": 1.0, "ssao": true, "ssil": false, "glow": true, "soft_shadow": true, "shadow_size": 4096, "sss": true, "reflect": 0.5},
	"medium": {"scale": 0.75, "grass": 0.7, "ssao": true, "ssil": false, "glow": true, "soft_shadow": false, "shadow_size": 2048, "sss": false, "reflect": 0.4},
	"low": {"scale": 0.55, "grass": 0.4, "ssao": false, "ssil": false, "glow": false, "soft_shadow": false, "shadow_size": 2048, "sss": false, "reflect": 0.3},
}

var level := "auto"
var sss := true

func preset() -> Dictionary:
	return PRESETS["high" if level == "auto" else level]

func next_level() -> String:
	level = LEVELS[(LEVELS.find(level) + 1) % LEVELS.size()]
	sss = preset().sss
	return level
