#!/usr/bin/env python3
"""동작 시험(--test=motion)의 결과를 기준과 견준다. 하나라도 벗어나면 1을 돌려준다.

기준은 웹 시제품과 Godot 판에서 잰 값에 여유를 둔 것이다. (Claude가 정한 결정, game/README.md)
"""
import json
import os
import sys

# 구간: (나아간 빠르기의 범위 m/s, 디딘 발의 미끄러짐 중앙값의 상한 m/s)
CHECKS = {
    "idle": ((0.0, 0.05), 0.03),
    # 사용자가 넓어진 땅에서 걷고 뛰는 것이 답답하다고 해서, 보폭과 박자를 함께 올렸다(#36). 걷기는 1.09에서 1.42 m/s,
    # 뛰기는 2.72에서 3.82 m/s가 되었다. 기준도 그만큼 옮겼다.
    "walk": ((1.3, 1.55), 0.03),
    # 달릴 때는 발이 닿는 순간의 멈칫거림을 줄이느라 디딘 발이 조금 미끄러진다: 초속 3.9 m로 가는 동안 초속 0.15 m 안팎 (#26)
    "run": ((3.5, 4.1), 0.2),
    "walk-again": ((1.3, 1.65), 0.03),
    "run2": ((3.5, 4.1), 0.2),
    "circle": ((1.25, 1.5), 0.05),
}


def main(path):
    r = json.load(open(path))
    bad = []
    # 같은 이름의 기록(motion.log)이 있으면 스크립트 오류도 찾는다. 땅의 높이를 격자 밖에서 읽은 오류가 숫자에는 드러나지 않고 지나갈 뻔했다 (#22)
    log = os.path.splitext(path)[0] + ".log"
    if os.path.exists(log):
        lines = open(log, encoding="utf-8", errors="replace").read().splitlines()
        err = [i for i, x in enumerate(lines) if "SCRIPT ERROR" in x or "SHADER ERROR" in x]
        for i in err[:3]:
            bad.append("스크립트 오류: " + " / ".join(x.strip() for x in lines[i:i + 2]))
    for seg, ((lo, hi), slip) in CHECKS.items():
        v = r[seg]
        if not lo <= v["travel_m_s"] <= hi:
            bad.append(f"{seg}: 나아간 빠르기 {v['travel_m_s']} m/s가 {lo}~{hi} 밖")
        if v["slip_median"] > slip:
            bad.append(f"{seg}: 디딘 발의 미끄러짐 중앙값 {v['slip_median']} m/s가 {slip} 초과")
    # 걷고 뛰는 동안 몸의 빠르기가 한 장 사이에 크게 바뀌지 않는다. 고치기 전의 뛰기는 발꿈치가 닿는 장마다 초속 1.4 m가 떨어졌다 (#26)
    for seg, top in {"walk": 0.4, "run": 0.4}.items():
        if r[seg]["jolt_m_s"] > top:
            bad.append(f"{seg}: 걸음마다 몸이 멈칫함 (한 장 사이의 빠르기 변화 {r[seg]['jolt_m_s']} m/s가 {top} 초과)")
    # 무작위로 돌아다녀도 막는 선을 넘거나 갈 수 있는 범위를 벗어나지 않는다
    if r["escape"]["leaks"] or r["escape"]["steps"] < 5000:
        bad.append(f"escape: 막는 선을 넘음 ({r['escape']['leaks']}번, {r['escape']['where'][:3]})")
    # 물가에서 막히지 않고 허리 깊이(0.9 m)까지 걸어 들어가서 선다
    if r["shore"]["states"].get("idle", 0) == 0 or r["shore"]["states"].get("walk", 0) == 0:
        bad.append(f"shore: 물에 걸어 들어가서 서지 않음 ({r['shore']['states']}, 끝 {r['shore']['end']})")
    if r["shore-out"]["y_end"] < 0.1:
        bad.append(f"shore-out: 물에서 뭍으로 걸어 나오지 못함 (끝 {r['shore-out']['end']})")
    if not 0.5 < -r["shore"].get("y_end", 0.0) < 1.0:
        bad.append(f"shore: 선 자리의 물의 깊이가 0.5~1.0 m가 아님 ({-r['shore'].get('y_end', 0.0):.2f} m)")
    # 비탈: 걸을 수 있는 곳에서 가장 가파른 줄(5.7도)을 오르내려도 걷는 빠르기가 평지와 같고, 발이 미끄러지지 않는다.
    # 디딘 발이 땅에서 뜨거나 묻힌 높이의 95번째 값이 4 cm 안이다(풀이 8~24 cm라 발끝이 가려지는 정도).
    # 처음에는 3 cm였다. 보폭을 15 % 늘리자 디딘 발이 몸에서 그만큼 멀어져서, 같은 비탈에서 2.96 cm가 3.48 cm가 되었다. (Claude가 정한 결정)
    for k in ("slope-up", "slope-down"):
        v = r[k]
        if not 1.3 <= v["travel_m_s"] <= 1.55:
            bad.append(f"{k}: 비탈을 걷는 빠르기 {v['travel_m_s']} m/s가 1.3~1.55 밖")
        if v["slip_median"] > 0.03:
            bad.append(f"{k}: 디딘 발의 미끄러짐 중앙값 {v['slip_median']} m/s가 0.03 초과")
    for k in ("walk", "run", "circle", "slope-up", "slope-down"):
        if r[k]["ground_err_p95_cm"] > 4.0:
            bad.append(f"{k}: 디딘 발이 땅에서 {r[k]['ground_err_p95_cm']} cm 뜨거나 묻힘 (95번째 값, 4 cm 초과)")
    # 돼지와 양 (#23): 10분 동안 울타리와 물건, 서로를 파고들지 않고(1 cm까지), 한자리에 갇히지 않는다. (Claude가 정한 결정)
    herd = r.get("animals", {}).get("animals", [])
    if len(herd) != 11:
        bad.append(f"animals: 짐승이 {len(herd)}마리 (11마리여야 함)")
    for i, a in enumerate(herd):
        if a["min_room_m"] < -0.01 or a["animal_gap_m"] < -0.01:
            bad.append(f"animals: {a['kind']} {i}번이 막는 것이나 다른 짐승을 파고듦 ({a['min_room_m']}, {a['animal_gap_m']} m)")
        if a["path_m"] < 8.0:
            bad.append(f"animals: {a['kind']} {i}번이 {r['animals']['secs']:.0f}초 동안 {a['path_m']} m만 움직임")
    # 롱하우스: 몸이 벽, 버팀목, 기둥, 화덕에 1 cm 넘게 파고들지 않는다. 비스듬히 부딪히면 벽을 따라 계속 가고,
    # 문 옆의 벽을 향해 걸으면 서고, 문을 향해 걸으면 들어가서 집 안에서 끝나고, 집 안에서 뛰면 화덕을 비켜 간다.
    house = ("house-slide", "house-wall", "house-enter", "house-inside", "house-bed", "house-table", "house-kids")
    for k in house:
        if r[k]["min_clear_m"] < -0.01:
            bad.append(f"{k}: 몸이 집에 {-r[k]['min_clear_m']:.3f} m 파고듦")
    if r["house-slide"]["travel_m_s"] < 1.0:
        bad.append(f"house-slide: 벽을 따라 미끄러지지 않음 ({r['house-slide']['travel_m_s']} m/s)")
    if r["house-wall"]["states"].get("idle", 0) == 0:
        bad.append("house-wall: 벽에 막혀도 서지 않음")
    if not r["house-enter"]["end_inside"] or r["house-enter"]["travel_m_s"] < 0.95:
        bad.append(f"house-enter: 문으로 들어가지 못함 (끝 {r['house-enter']['end_local']}, {r['house-enter']['travel_m_s']} m/s)")
    if not r["house-inside"]["end_inside"] or r["house-inside"]["travel_m_s"] < 2.0:
        bad.append(f"house-inside: 집 안에서 막힘 (끝 {r['house-inside']['end_local']}, {r['house-inside']['travel_m_s']} m/s)")
    # 가구: 부부 침대(집의 z -2.83..-1.28)를 향해 걸으면 앞에서 서고, 식탁의 통로 쪽 긴 의자(z 1.22..1.54)는
    # 가장자리를 따라 비켜 간다
    if r["house-bed"]["states"].get("idle", 0) == 0 or r["house-bed"]["end_local"][1] < -1.1:
        bad.append(f"house-bed: 침대 앞에서 서지 않음 (끝 {r['house-bed']['end_local']})")
    # (긴 의자의 가장자리를 따라 동쪽 끝(x 5.4)을 지나고, 긴 의자 속으로 들어가지 않는다)
    if r["house-table"]["travel_m_s"] < 0.6 or r["house-table"]["end_local"][0] < 5.4 \
            or r["house-table"]["end_local"][1] > 1.1:
        bad.append(f"house-table: 식탁을 따라 비켜 가지 못함 (끝 {r['house-table']['end_local']}, {r['house-table']['travel_m_s']} m/s)")
    # (화덕(z -0.645까지)과 아이 침대(z -1.43부터) 사이를 지나 아이 침대 옆(x 1.2 너머)까지 간다)
    if r["house-kids"]["travel_m_s"] < 0.8 or r["house-kids"]["end_local"][0] < 1.2:
        bad.append(f"house-kids: 화덕 뒤의 통로가 막힘 (끝 {r['house-kids']['end_local']}, {r['house-kids']['travel_m_s']} m/s)")
    # 바자울 (#18): 열린 문으로는 해변(z 16.8 너머)과 방목지(z -32 너머)로 나가고, 울타리로 뛰어가면 앞에서 서거나 따라 미끄러지고,
    # 몸이 울타리 속으로 들어가지 않는다. (Claude가 정한 결정)
    fence = ("fence-gate", "fence-gate-north", "fence-stop", "fence-slide", "fence-bridge", "fence-field", "fence-garden", "fence-hay", "yard-store", "yard-well", "yard-jetty", "yard-jetty-edge", "yard-rack", "yard-pell", "yard-butt",
             "store-enter", "store-side", "store-leave")
    for k in fence:
        if r[k]["min_clear_m"] < -0.01:
            bad.append(f"{k}: 몸이 울타리에 {-r[k]['min_clear_m']:.3f} m 파고듦")
    if r["fence-gate"]["end"][1] < 18.0 or r["fence-gate"]["travel_m_s"] < 0.95:
        bad.append(f"fence-gate: 해변 쪽 문으로 나가지 못함 (끝 {r['fence-gate']['end']})")
    if r["fence-gate-north"]["end"][1] > -34.0 or r["fence-gate-north"]["travel_m_s"] < 2.4:
        bad.append(f"fence-gate-north: 방목지 쪽 문으로 나가지 못함 (끝 {r['fence-gate-north']['end']})")
    if r["fence-stop"]["states"].get("idle", 0) == 0 or r["fence-stop"]["end"][1] > 17.0:
        bad.append(f"fence-stop: 울타리 앞에서 서지 않음 (끝 {r['fence-stop']['end']})")
    if r["fence-slide"]["travel_m_s"] < 1.5:
        bad.append(f"fence-slide: 울타리를 따라 나아가지 않음 ({r['fence-slide']['travel_m_s']} m/s)")
    if r["brook-cross"]["end"][0] < 63.0 or r["brook-cross"]["travel_m_s"] < 2.2:
        bad.append(f"brook-cross: 개울을 뛰어서 건너지 못함 (끝 {r['brook-cross']['end']})")
    if r["brook-bank"]["end"][0] < 65.0:
        bad.append(f"brook-bank: 개울의 둑을 걸어서 오르지 못함 (끝 {r['brook-bank']['end']})")
    if r["brook-rail"]["y_end"] < 1.8:
        bad.append(f"brook-rail: 다리의 옆으로 떨어짐 (끝 {r['brook-rail']['end']})")
    if r["fence-bridge"]["end"][0] < 69.5 or r["fence-bridge"]["travel_m_s"] < 2.4:
        bad.append(f"fence-bridge: 다리를 건너 밭의 문으로 들어가지 못함 (끝 {r['fence-bridge']['end']})")
    if r["fence-field"]["states"].get("idle", 0) == 0 or r["fence-field"]["end"][1] < -62.6:
        bad.append(f"fence-field: 밭의 북쪽 울타리 앞에서 서지 않음 (끝 {r['fence-field']['end']})")
    if r["fence-garden"]["end"][1] < -0.3 or r["fence-garden"]["travel_m_s"] < 0.95:
        bad.append(f"fence-garden: 텃밭의 문으로 들어가지 못함 (끝 {r['fence-garden']['end']})")
    if r["yard-store"]["states"].get("idle", 0) == 0 or r["yard-store"]["end"][0] > 13.8:
        bad.append(f"yard-store: 창고의 벽 앞에서 서지 않음 (끝 {r['yard-store']['end']})")
    # 식료품 창고 (#20): 문으로 걸어 들어가 뒤의 자루 앞까지 가고, 안의 궤와 통 속으로 들어가지 않고, 문으로 다시 나온다
    if not r["store-enter"]["end_inside"] or r["store-enter"]["end"][0] < 18.0:
        bad.append(f"store-enter: 창고의 안쪽까지 들어가지 못함 (끝 {r['store-enter']['end']})")
    if not r["store-side"]["end_inside"]:
        bad.append(f"store-side: 창고의 벽을 뚫고 나감 (끝 {r['store-side']['end']})")
    if r["store-leave"]["end_inside"] or r["store-leave"]["end"][0] > 12.5:
        bad.append(f"store-leave: 창고에서 나오지 못함 (끝 {r['store-leave']['end']})")
    # 해변 (#21): 선착장의 끝(z 39.2)까지 걸어가서 서고, 널의 옆으로 떨어지지 않고, 덕장 앞에서 선다
    if r["yard-jetty"]["end"][1] < 38.3 or r["yard-jetty"]["end"][1] > 39.0 or r["yard-jetty"]["states"].get("idle", 0) == 0:
        bad.append(f"yard-jetty: 선착장 끝까지 걸어가지 못함 (끝 {r['yard-jetty']['end']})")
    if abs(r["yard-jetty-edge"]["end"][0] - 7.0) > 0.75:
        bad.append(f"yard-jetty-edge: 선착장의 옆으로 벗어남 (끝 {r['yard-jetty-edge']['end']})")
    if r["yard-pell"]["end"][0] < 23.6 or r["yard-pell"]["travel_m_s"] < 1.6:
        bad.append(f"yard-pell: 수련장의 말뚝을 비켜 지나가지 못함 (끝 {r['yard-pell']['end']})")
    if r["yard-butt"]["end"][0] > 30.2 and abs(r["yard-butt"]["end"][1] + 10.4) < 0.7:
        bad.append(f"yard-butt: 과녁을 뚫고 지나감 (끝 {r['yard-butt']['end']})")
    if r["yard-rack"]["states"].get("idle", 0) == 0 or r["yard-rack"]["end"][1] > 23.4:
        bad.append(f"yard-rack: 덕장 앞에서 서지 않음 (끝 {r['yard-rack']['end']})")
    if r["yard-well"]["end"][0] < 9.5 or r["yard-well"]["travel_m_s"] < 1.8:
        bad.append(f"yard-well: 우물을 비켜 지나가지 못함 (끝 {r['yard-well']['end']})")
    if r["fence-hay"]["end"][0] > -36.5 or r["fence-hay"]["travel_m_s"] < 1.8:
        bad.append(f"fence-hay: 건초더미를 비켜 지나가지 못함 (끝 {r['fence-hay']['end']})")
    for k in ["idle", "walk", "run", "walk-again", "run2", "circle", "shore", "shore-out", "brook-cross", "brook-bank", "brook-rail", "slope-up", "slope-down", *house, *fence]:
        v = r[k]
        extra = f"  몸과 벽 사이 최소 {v['min_clear_m']:.3f} m  끝 {v.get('end_local', v.get('end'))}" if "min_clear_m" in v else ""
        ge = f"  땅과의 차 p95 {v.get('ground_err_p95_cm', 0):.1f} cm"
        print(f"{k:11s} {v['travel_m_s']:6.3f} m/s  미끄러짐 중앙값 {v['slip_median']:.3f}  p90 {v['slip_p90']:.3f}{ge}  {v['states']}{extra}")
    for b in bad:
        print(f"::error::{b}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
