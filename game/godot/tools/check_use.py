#!/usr/bin/env python3
"""가구를 쓰는 시험(--test=use)의 결과를 기준과 견준다. 넘으면 1로 끝난다.

실행: python3 tools/check_use.py <use.json>
"""
import json
import sys

LIMIT = {"slide_mm": 12.0, "hips_low": 0.45, "miss_mm": 5.0, "reach_s": 14.0}   # Claude가 정한 기준. 지금 값은 4.1, 0.56, 0.0, 8.1
KINDS = {"sit", "lie", "look"}


def main():
    try:
        d = json.load(open(sys.argv[1]))
    except (OSError, ValueError) as e:
        print("::error::가구 시험의 결과를 읽지 못함: %s" % e); return 1
    bad = ["%s" % f for f in d["fail"]]; got = {s["kind"] for s in d["spots"]}
    if KINDS - got:
        bad.append("시험하지 못한 동작: %s" % ", ".join(sorted(KINDS - got)))
    for s in d["spots"]:
        for k in ("slide_mm", "miss_mm", "reach_s"):
            if s.get(k, 0) > LIMIT[k]:
                bad.append("%s %s: %s %.1f > %.1f" % (s["kind"], s["slot"], k, s[k], LIMIT[k]))
        if s["kind"] != "look" and s.get("hips_y", 1) < LIMIT["hips_low"]:
            bad.append("%s %s: 골반의 높이 %.2f" % (s["kind"], s["slot"], s["hips_y"]))
        print("%-5s %-14s 걸어가기 %.1f초, 발의 미끄러짐 %.1f mm" % (s["kind"], s["slot"], s.get("reach_s", 0), s.get("slide_mm", 0)))
    for b in bad:
        print("::error::" + b)
    print("가구 시험:", "실패" if bad else "통과"); return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
