#!/usr/bin/env python3
"""동작 시험(--test=motion)의 결과를 기준과 견준다. 하나라도 벗어나면 1을 돌려준다.

기준은 웹 시제품과 Godot 판에서 잰 값에 여유를 둔 것이다. (Claude가 정한 결정, game/README.md)
"""
import json
import sys

# 구간: (나아간 빠르기의 범위 m/s, 디딘 발의 미끄러짐 중앙값의 상한 m/s)
CHECKS = {
    "idle": ((0.0, 0.05), 0.03),
    "walk": ((1.0, 1.2), 0.03),
    # 뛰기의 아래 끝은 2.8에서 2.6으로 내렸다. 발끝 각도를 사람의 범위로 모은 판(#13)에서, 발로 잰 뛰기의 빠르기가
    # 3.02에서 2.90 m/s가 되어 골반으로 잰 값(2.87)과 맞았다. 게임은 이 값의 0.94배쯤으로 나아간다(출발과 방향 바꾸기).
    "run": ((2.6, 3.3), 0.03),
    "walk-again": ((0.95, 1.2), 0.03),
    "run2": ((2.6, 3.3), 0.03),
    "circle": ((0.9, 1.2), 0.05),
}


def main(path):
    r = json.load(open(path))
    bad = []
    for seg, ((lo, hi), slip) in CHECKS.items():
        v = r[seg]
        if not lo <= v["travel_m_s"] <= hi:
            bad.append(f"{seg}: 나아간 빠르기 {v['travel_m_s']} m/s가 {lo}~{hi} 밖")
        if v["slip_median"] > slip:
            bad.append(f"{seg}: 디딘 발의 미끄러짐 중앙값 {v['slip_median']} m/s가 {slip} 초과")
    if r["fence"]["states"].get("idle", 0) == 0:
        bad.append("fence: 울타리에 막혀도 서지 않음")
    # 롱하우스: 몸이 벽과 버팀목에 1 cm 넘게 파고들지 않고, 비스듬히 부딪히면 벽을 따라 계속 가고, 문을 향해 걸으면 선다
    for k in ("house-slide", "house-door"):
        if r[k]["min_clear_m"] < -0.01:
            bad.append(f"{k}: 몸이 집에 {-r[k]['min_clear_m']:.3f} m 파고듦")
    if r["house-slide"]["travel_m_s"] < 1.0:
        bad.append(f"house-slide: 벽을 따라 미끄러지지 않음 ({r['house-slide']['travel_m_s']} m/s)")
    if r["house-door"]["states"].get("idle", 0) == 0:
        bad.append("house-door: 벽에 막혀도 서지 않음")
    for k in ["idle", "walk", "run", "walk-again", "run2", "circle", "fence", "house-slide", "house-door"]:
        v = r[k]
        extra = f"  몸과 집 사이 최소 {v['min_clear_m']:.3f} m" if "min_clear_m" in v else ""
        print(f"{k:11s} {v['travel_m_s']:6.3f} m/s  미끄러짐 중앙값 {v['slip_median']:.3f}  p90 {v['slip_p90']:.3f}  {v['states']}{extra}")
    for b in bad:
        print(f"::error::{b}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
